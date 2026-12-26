"""Independent source checks. Results are diagnostic, never a coordinate transform."""
from __future__ import annotations
from decimal import Decimal as D, InvalidOperation, localcontext
import argparse, json, math
from pathlib import Path

def dec(x):
    try:
        if isinstance(x,bool) or x is None: raise ValueError
        d=D(str(x).strip())
        if not d.is_finite() or abs(d.adjusted())>45 or len(d.as_tuple().digits)>45:
            raise ValueError
        return d
    except (InvalidOperation,TypeError,ValueError) as e:
        raise ValueError('数值为空、非有限或精度越界') from e

def total(parts, stated):
    """Same unit only. If and only if written decimals are the display resolutions,
    the maximum bound assumes each value was independently rounded to its last place."""
    if not parts: raise ValueError('无明细')
    with localcontext() as ctx:
        ctx.prec=160
        p=[dec(n) for n in parts]
        s=dec(stated)
        delta=sum(p)-s
        bound=sum(D(10)**v.as_tuple().exponent for v in [*p,s])/2
        return {'sum':str(sum(p)),'stated':str(s),'difference':str(delta),
                'half_unit_bound':str(bound),'exact':delta==0,
                'beyond_rounding':abs(delta)>bound}

def _pair(row):
    if not isinstance(row,(tuple,list)) or len(row)!=2:raise ValueError('平面坐标须为双列')
    return tuple(float(dec(v)) for v in row)

def _seg(a,b,p,eps=1e-7):
    x,y=a; dx=b[0]-x; dy=b[1]-y
    dist=math.hypot(dx,dy)
    if dist<eps:return math.dist(a,p)<eps
    return abs((p[0]-x)*dy-(p[1]-y)*dx)<=eps*dist and -eps*dist<=(p[0]-x)*dx+(p[1]-y)*dy<=dist*(dist+eps)

def _locate(ring,p):
    result=False
    x,y=p
    for i,a in enumerate(ring):
        b=ring[i-1]
        if _seg(a,b,p):return 'edge'
        if (a[1]>y)!=(b[1]>y) and x<a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1]):result=not result
    return 'inside' if result else 'outside'

def valid_ring(boundary):
    ring=[_pair(row) for row in boundary]
    if ring and ring[0]==ring[-1]:ring.pop()
    if not 3<=len(ring)<=4096 or len(set(ring))!=len(ring):
        raise ValueError('矿界需 3~4096 个不同角点')
    if max(abs(v) for p in ring for v in p)>1e9:raise ValueError('平面米制坐标超出本检查范围')
    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    for i,a in enumerate(ring):
        b=ring[i-1]
        if math.dist(a,b)<1e-6 or _seg(a,b,ring[i-2]) or _seg(b,ring[i-2],a):
            raise ValueError('矿界存在过短边或折返')
        for j in range(i-1):
            if i==len(ring)-1 and j==0:continue
            c,d=ring[j],ring[j-1]
            if (_seg(a,b,c) or _seg(a,b,d) or _seg(c,d,a) or _seg(c,d,b) or
                (side(a,b,c)*side(a,b,d)<0 and side(c,d,a)*side(c,d,b)<0)):
                raise ValueError('矿界非相邻边接触或相交')
    area=abs(math.fsum(side(ring[0],ring[i-1],ring[i]) for i in range(2,len(ring))))/2
    if area<1e-6:raise ValueError('无效矿界面积')
    return ring,area

def compare_xy(boundary, points, zmin=None, zmax=None):
    """Boundary is in the chosen metre reference. Test, don't settle, hypotheses."""
    ring,area=valid_ring(boundary)
    if not points:raise ValueError('缺少孔口或控制点')
    if (zmin is None)!=(zmax is None):raise ValueError('同时给出上下限或同时不提供')
    if zmin is not None:
        zmin,zmax=float(dec(zmin)),float(dec(zmax))
        if not zmin<zmax:raise ValueError('无效标高区间')
    rows={}
    for p in points:
        name=p['id']
        if not isinstance(name,str) or not name.strip() or name.strip().casefold() in rows:raise ValueError('点号重复或未填写')
        a,b=_pair([p['a'],p['b']])
        if max(abs(a),abs(b))>1e12: raise ValueError('待检坐标过大')
        rows[name.strip().casefold()]=(name,a,b,None if p.get('z') is None else float(dec(p['z'])))
    hypotheses=[]
    for factor in (1.,1000.,.001):
        for swap in (False,True):
            q={'inside':[],'outside':[],'edge':[]}
            for name,a,b,z in rows.values():
                x,y=(b,a) if swap else (a,b)
                q[_locate(ring,(x*factor,y*factor))].append(name)
            hypotheses.append(dict(east_col='b' if swap else 'a',north_col='a' if swap else 'b',to_m=factor,
                                   inside_or_edge=len(q['inside'])+len(q['edge']),**q))
    return dict(area_m2=area,vertex_count=len(ring),point_count=len(rows),hypotheses=hypotheses,
                z_not_compared=[name for name,_,_,z in rows.values() if z is None or zmin is None],
                z_outside=[name for name,_,_,z in rows.values() if z is not None and zmin is not None and not zmin<=z<=zmax],
                warning='平面落区仅用于发现列序和单位疑点。孔口可在采区外或不在采矿标高带，需独立控制点或测量记录复核。')

def audit(data):
    out={'balances':[],'review':[]}
    if 'coordinates' in data:
        out['coordinates']=compare_xy(**data['coordinates'])
        out['review'].append('需人工核实坐标基准、带号、轴向和单位')
    ids=set()
    for row in data.get('balances',[]):
        name=row['id']
        if not isinstance(name,str) or not name.strip() or name in ids:raise ValueError('重复或空白核查项')
        ids.add(name)
        u=row['unit']
        if not isinstance(u,str) or not u.strip():raise ValueError('未提供计量单位')
        if not isinstance(row['parts'], list) or not row['parts']:raise ValueError('明细应为非空列表')
        if any(v.get('unit')!=u for v in row['parts']+[row['total']]):raise ValueError('本项单位混用，请分开复核')
        check=total([p['value'] for p in row['parts']],row['total']['value'])
        out['balances'].append(dict(id=name,unit=u,**check))
        if not check['exact']:out['review'].append(name)
    if not ids and 'coordinates' not in data:raise ValueError('未提供核查表或坐标')
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description='同量纲明细合计、孔口坐标列序与单位假设检查')
    p.add_argument('input',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args()
    try:
        data=json.loads(args.input.read_text('utf-8-sig'))
        result=audit(data)
        with args.output.open('x',encoding='utf8') as f:
            json.dump(result,f,ensure_ascii=False,allow_nan=False,indent=2)
        print('复核提示',len(result['review']))
    except (ValueError,TypeError,AttributeError,KeyError,OSError) as e:p.error(str(e))

