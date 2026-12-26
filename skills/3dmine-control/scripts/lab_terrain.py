"""Terrain practice, geometry checks and marker-based contour elevation. Python 3.10+."""
from __future__ import annotations

from collections import Counter
from fnmatch import fnmatchcase
from pathlib import Path
from math import atan2, degrees, dist, hypot, isfinite
import argparse
import csv
import json
import re

from geometry_to_dxf import export

def obj(layer, pts, kind='polyline', closed=False):
    item = dict(type=kind, layer=layer, vertices=list(pts))
    if closed:
        item['closed'] = True
    return item

def dxf(dest, items):
    export(dict(schema='3dmine-geometry/1', objects=list(items)), dest)

def table(p, rows):
    with p.open('x', encoding='utf-8-sig', newline='') as f:
        csv.writer(f).writerows(rows)

def finite(a, name='数值', low=-1e9, high=1e9):
    if type(a) not in (int, float) or not low <= a <= high or not isfinite(a):
        raise ValueError(f'{name} 需要有限数，范围 {low} 至 {high}')
    return float(a)

def one(d, key, default=None):
    values = [t for k,t in d if k==key]
    if len(values) > 1:
        raise ValueError('DXF 属性重复：'+str(key))
    if values:
        return values[0]
    if default is not None:
        return default
    raise ValueError('DXF 属性缺失：'+str(key))

def get_lines(path, layer=None):
    """Strict text DXF polyline reader. Deliberately rejects other geometry in the chosen layer."""
    path=Path(path)
    if path.stat().st_size>32*1024**2:
        raise ValueError('超过 32 MiB，请先按地形图层或区域分件')
    with path.open('rb') as f:
        data=f.read().splitlines()
    if len(data)%2 or not data:
        raise ValueError('需要成对的文本 DXF 组码和值')
    pairs=[(int(k), v.strip()) for k,v in zip(data[::2],data[1::2])]
    if pairs[-1]!=(0,b'EOF'):
        raise ValueError('缺少 DXF 文件结束标记')
    ixs=[i+2 for i in range(len(pairs)-1) if pairs[i:i+2]==[(0,b'SECTION'),(2,b'ENTITIES')]]
    if len(ixs)!=1:
        raise ValueError('需要一个 ENTITIES 段')
    i=ixs[0];j=pairs.index((0,b'ENDSEC'),i)
    ix=[k for k in range(i,j) if not pairs[k][0]]+[j]
    entries=[(pairs[a][1],pairs[a+1:b]) for a,b in zip(ix,ix[1:])]
    def value(r,code,default=None):
        return finite(float(one(r,code,default)),str(code))
    def simple(r):
        if (value(r,210,0),value(r,220,0),value(r,230,1))!=(0,0,1):
            raise ValueError('未支持非默认挤出方向，请先转换到世界坐标')
        if any(k in (39,40,41,42,43) and float(v)!=0 for k,v in r):
            raise ValueError('带厚度、宽度或圆弧的线请先另存为无宽度直段')
    if layer is not None and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,30}|0',layer):
        raise ValueError('选择层需为 ASCII 名称或 0')
    output=[]; i=0; point_count=0
    while i<len(entries):
        tag,r=entries[i];i+=1
        src=one(r,8,b'0')
        children=[]
        if tag==b'POLYLINE':
            while i<len(entries) and entries[i][0]==b'VERTEX':
                children.append(entries[i][1]);i+=1
            if i>=len(entries) or entries[i][0]!=b'SEQEND':
                raise ValueError('POLYLINE 缺少 SEQEND')
            i+=1
        if layer is not None and src.upper()!=layer.upper().encode('ascii'):
            continue
        if tag not in (b'POLYLINE', b'LWPOLYLINE'):
            raise ValueError('选定范围仅支持多段线，请先隔离：'+tag.decode('ascii','replace'))
        flags=int(one(r,70,0)); simple(r)
        if tag==b'LWPOLYLINE':
            if flags & ~(1|128): raise ValueError('不支持的轻量线标记')
            z=value(r,38,0)
            xy=[(k,finite(float(v))) for k,v in r if k in (10,20)]
            count=int(one(r,90))
            if not 2<=count<=200000 or len(xy)!=2*count or any(k != (10 if n%2==0 else 20) for n,(k,_) in enumerate(xy)):
                raise ValueError('轻量线坐标次序或点数异常')
            pts=[(a[1],b[1],z) for a,b in zip(xy[::2],xy[1::2])]
        else:
            if flags & ~(1|8|128): raise ValueError('非普通线，请剔除网面、曲线拟合或样条')
            pts=[]
            for v in children:
                simple(v)
                if int(one(v,70,0)) & ~32:
                    raise ValueError('不支持的顶点类型')
                pts.append((value(v,10),value(v,20),value(v,30) if flags&8 else value(r,30,0)))
        closed=bool(flags&1)
        if closed and pts and pts[0]==pts[-1]:
            pts.pop()
        if len(pts)<(3 if closed else 2) or any(p[:2]==q[:2] for p,q in edges(pts,closed)):
            raise ValueError('点数不足或存在平面零长度线段')
        point_count+=len(pts)
        if point_count>100000 or len(output)>=10000:
            raise ValueError('超过十万点或一万个图元，请拆分')
        output.append(obj(src.decode('ascii','replace'),pts,closed=closed))
    if not output: raise ValueError('所选范围没有可用多段线')
    return output

def edges(pts,closed=False):
    return zip(pts,pts[1:]+(pts[:1] if closed else []))

def minus(a,b): return (a[0]-b[0],a[1]-b[1])
def det(u,v): return u[0]*v[1]-u[1]*v[0]
def orient(a,b,p): return det(minus(b,a),minus(p,a))
def crossat(a,b,c,d,tol=1e-8):
    """Proper single hit, distances in drawing units. Touches are not counted twice."""
    u=minus(b,a);v=minus(d,c);w=minus(c,a)
    lu,lv=hypot(*u),hypot(*v)
    if min(lu,lv)<=tol:
        raise ValueError('线段比容差短')
    if any(max(a[k],b[k])+tol<min(c[k],d[k]) or max(c[k],d[k])+tol<min(a[k],b[k]) for k in (0,1)):
        return None
    delta=det(u,v)
    if abs(delta)<1e-13*lu*lv:
        if abs(det(w,u))<=tol*lu:
            raise ValueError('近共线或重合，需调整标志线')
        return None
    t=det(w,v)/delta; s=det(w,u)/delta
    m=min(t*lu,(1-t)*lu,s*lv,(1-s)*lv)
    if m < -tol:return None
    if m<=tol or abs(delta)<1e-8*lu*lv:
        raise ValueError('交点过近顶点或近乎相切，需调整标志线')
    return t

def assign(lines, start, step, marker, tol=1e-7, *, replace=False, partial=False):
    start=finite(start);step=finite(step);tol=finite(tol,'平面容差',1e-10,0.1)
    if not step or start+step==start:raise ValueError('高差不能为零或小于可表达精度')
    x1,y1,x2,y2=map(finite,marker);a=(x1,y1);b=(x2,y2)
    if dist(a,b)<=tol:raise ValueError('标志线过短')
    hits=[];misses=[]
    for i,item in enumerate(lines,1):
        pts=item['vertices']; closed=item.get('closed',False)
        ts=[t for c,d in edges(pts,closed) if (t:=crossat(a,b,c,d,tol)) is not None]
        if len(ts)>1:raise ValueError(f'第 {i} 条线多次穿越，需拆分标志线')
        if not ts:
            misses.append(i);continue
        if any(p[2]!=0 for p in pts) and not replace:
            raise ValueError('输入已有非零高程。复核后才能在新文件重算，显式使用 --replace-z')
        hits.append((ts[0],i))
    if not hits:raise ValueError('没有穿越任何目标线')
    if misses and not partial:raise ValueError(f'有 {len(misses)} 条未相交，检查范围或启用 --only-hit')
    hits.sort(); result=[];record=[];last=None
    for j,(t,i) in enumerate(hits):
        if last is not None and (t-last)*dist(a,b)<=tol:raise ValueError('两个交点重合或过近')
        last=t
        item=lines[i-1];z=finite(start+j*step)
        pts=[(x,y,z) for x,y,_ in item['vertices']]
        result.append(obj('CONTOUR',pts,closed=item.get('closed',False)))
        record.append([j+1,i,x1+t*(x2-x1),y1+t*(y2-y1),z,len(pts),min(p[2] for p in item['vertices']),max(p[2] for p in item['vertices'])])
    return result,record,misses

def records(rows):
    return [['交次','源线序号','交点X','交点Y','新Z','点数','原最小Z','原最大Z'],*rows]

def xyz_transform(pairs):
    (a,c),(b,d)=pairs[:2]
    u=minus(b,a);v=minus(d,c)
    l=hypot(*u);h=hypot(*v)
    if not l*h or not any(orient(a,b,p)!=0 for p,q in pairs[2:]):
        raise ValueError('需一条有效基线和独立非共线控制点')
    r=sum(x*y for x,y in zip(u,v))/l**2
    s=det(u,v)/l**2
    def calc(p):
        x,y=minus(p,a);return c[0]+r*x-s*y,c[1]+s*x+r*y
    return h/l,degrees(atan2(s,r)),calc

def bezier(ctrl,t):
    # A cubic Bezier is a degree-3 B-spline with just two fully repeated knots.
    q=ctrl
    while len(q)>1:
        q=[tuple((1-t)*x+t*y for x,y in zip(a,b)) for a,b in zip(q,q[1:])]
    return q[0]

def strip_grid(lines):
    cols=sorted([sorted(o['vertices'],key=lambda p:p[1]) for o in lines])
    if len(cols)<2 or any(len(col)<2 for col in cols):
        raise ValueError('需要至少两行两列')
    ys=[p[1] for p in cols[0]];xs=[col[0][0] for col in cols]
    if len(set(ys))!=len(ys) or len(set(xs))!=len(xs) or any(
        len({p[0] for p in col})!=1 or [p[1] for p in col]!=ys for col in cols):
        raise ValueError('本例仅接受相同 Y 采样的平行直列')
    return cols

def triangles(cols):
    for left,right in zip(cols,cols[1:]):
        for a,b,c,d in zip(left,right,left[1:],right[1:]):
            yield (a,b,d)
            yield (a,d,c)

def edge_stats(faces):
    edgeset=Counter(tuple(sorted((a,b))) for t in faces for a,b in edges(t,True))
    return sum(v==1 for v in edgeset.values()),sum(v>2 for v in edgeset.values())

def query(faces,p):
    found=[]
    for a,b,c in faces:
        q=orient(a,b,c)
        if not q:raise ValueError('零面积投影')
        w=[orient(u,v,p)/q for u,v in ((b,c),(c,a),(a,b))]
        if min(w)>=-1e-12:
            found.append(sum(x*t[2] for x,t in zip(w,(a,b,c))))
    if not found:return None
    if max(found)-min(found)>1e-7:raise ValueError('相同 XY 的高程不一致')
    return found[0]

def contour_segments(faces,levels):
    for z in levels:
        for f in faces:
            ps=[]
            for a,b in edges(f,True):
                if min(a[2],b[2])<=z<max(a[2],b[2]):
                    t=(z-a[2])/(b[2]-a[2])
                    ps.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),z))
            if len(ps)==2 and dist(*ps)>1e-7:yield obj('RECONTOUR',ps)


def cleanup(lines):
    seen=set();result=[];zero=dups=0
    for pts in lines:
        keep=[]
        for p in pts:
            if not keep or keep[-1]!=p:keep.append(p)
            else:zero+=1
        key=min(tuple(keep),tuple(reversed(keep)))
        if key in seen:dups+=1;continue
        seen.add(key);result.append(keep)
    faults=[]
    for i,line in enumerate(result):
        for j in range(i,len(result)):
            for a,(p,q) in enumerate(edges(line)):
                for b,(r,s) in enumerate(edges(result[j])):
                    if i==j and b<=a+1:continue
                    t=crossat(p,q,r,s)
                    if t is not None:faults.append((i+1,j+1,p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
    return result,zero,dups,faults

def join_check(a,b,gap,angle):
    # Oriented segments: bridge from the end of a to the beginning of b.
    if a[-1][2]!=b[0][2]:return False,'高程不相同'
    space=dist(a[-1],b[0])
    if space>gap:return False,'断距超限'
    u,w,v=minus(a[-1],a[-2]),minus(b[0],a[-1]),minus(b[1],b[0])
    def deviation(u,v):
        return abs(degrees(atan2(det(u,v),sum(p*q for p,q in zip(u,v)))))
    turn=max(deviation(u,w),deviation(w,v)) if space else deviation(u,v)
    if turn>angle:return False,'方向不连续'
    return True,'通过'

def require(condition):
    if not condition: raise ValueError('示例内部复算不一致，请检查输入')

def graph(target,cols,center, smooth,ctrl,curve):
    # Three numbered panels; labels use drawing-unit numbers only.
    s=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 510" width="1080" height="510">',
       '<rect width="1080" height="510" fill="#f3f6f4"/><style>text{font-family:Microsoft YaHei,Arial,sans-serif;fill:#19364b} .muted{fill:#497083;font-size:16px} .h{font-size:22px;font-weight:bold}</style>',
       '<text x="35" y="45" class="h">从线到地表　·　同一批测点的三次检查</text>']
    def path(pts,color='#147e76',weight=2,extra=''):
        s.append(f'<polyline fill="none" points="{" ".join(f"{x:.3f},{y:.3f}" for x,y in pts)}" stroke="{color}" stroke-width="{weight}" {extra}/>')
    def label(x,y,text,cls='muted'):
        s.append(f'<text x="{x}" y="{y}" class="{cls}">{text}</text>')
    for i,title in enumerate(('01　曲线离散','02　按穿越顺序赋高程','03　平滑前后剖面')):
        x=30+i*344
        s.append(f'<rect x="{x}" y="70" width="328" height="410" rx="14" fill="white"/>')
        label(x+22,112,title,'h')
    into=lambda p:(60+3.27*p[0],356-3.6*p[1])
    path(list(map(into,ctrl)),'#cc8361',2,'stroke-dasharray="5 4"')
    path(list(map(into,curve)),'#147e76',3)
    for p in curve[::max(1,len(curve)//12)]:
        x,y=into(p);s.append(f'<circle cx="{x}" cy="{y}" r="3.7" fill="#19364b"/>')
    label(54,418,f'输出 {len(curve)-1} 条弦，保留两端。')
    label(54,448,'虚线是控制多边形。')
    for i,c in enumerate(cols):
        x=410+63*i
        path([(x,160),(x,360)],'#147e76',2.5)
        label(x-19,149,f'{c[0][2]:g}')
    path([(395,268),(687,268),(676,261)],'#b74826',3)
    path([(687,268),(676,275)],'#b74826',3)
    label(396,418,'只穿一次，避开所有顶点。')
    label(396,448,'箭头由西向东，起点在左。')
    high=max(center+smooth);low=min(center+smooth)
    for v,color in [(center,'#b74826'),(smooth,'#147e76')]:
        pts=[(748+i*66,355-(z-low)*186/(high-low)) for i,z in enumerate(v)]
        path(pts,color,3)
        for x,y in pts:s.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{color}"/>')
    label(739,418,f'中点从 {center[2]:.2f} 变为 {smooth[2]:.2f}。')
    label(739,448,'橙色为原值，青色为平滑值。')
    with target.open('x',encoding='utf8') as f:f.write('\n'.join(s+['</svg>']))

def run(out: Path,config=None):
    cfg=dict(config or {})
    path=cfg.pop('contour_dir',None)
    step=finite(cfg.pop('step',5),'高差',0.5,50)
    start=finite(cfg.pop('start',100),'起始值',-500,900)
    bump=finite(cfg.pop('bump',3),'中点扰动',0.1,20)
    n=cfg.pop('segments',32)
    if type(n) is not int or not 4<=n<=512:raise ValueError('分段数应为 4–512 的整数')
    if cfg:raise ValueError('不识别的设置 '+','.join(cfg))
    out=Path(out)
    xs=[0,20,40,60,80];ys=[0,15,30,45,60]
    base=[obj('CONTOUR',[(x,y,0) for y in ys]) for x in xs]
    if path:
        source=get_lines(Path(path)/'A_待赋高程.dxf')
        if sorted(o['vertices'] for o in source)!=[o['vertices'] for o in base] or any(o.get('closed') for o in source):
            raise ValueError('练习 01 的五条线或点序发生变化。自有线请用 mark 子命令')
        base=source
    enriched,report,miss=assign(base,start,step,(-5,28,85,28))
    cols=strip_grid(enriched)
    if path:
        ref=strip_grid(get_lines(Path(path)/'B_对照线.dxf'))
        for i,col in enumerate(cols):
            require([(x,y,100+i*5) for x,y,z in col]==ref[i])
    out.mkdir(parents=True,exist_ok=False)
    lessons={}
    def lesson(k,files,effect,check,limit):
        require(all((out/f).stat().st_size>0 for f in files))
        lessons[k]=dict(effect=effect,files=files,check=check,limit=limit)
    def save(f,obs):dxf(out/f,obs)
    meta={'start':start,'step':step,'segments':n,'bump':bump,'input':'01' if path else 'internal'}
    (out/'parameters.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
    # Source, tie points and scale.
    controls=[((0,0),(310,220)),((100,0),(470,340)),((0,50),(250,300))]
    scale,rot,calc=xyz_transform(controls)
    resids=[dist(calc(a),b) for a,b in controls]
    require(abs(scale-2)<1e-10 and max(resids)<1e-10)
    source=base+[obj('CHECK',[(x,y,start)],'point') for x,y in ((0,0),(40,30),(80,60))]+[obj('FRAME',[(-10,-10,0),(90,-10,0),(90,70,0),(-10,70,0)],closed=True)]
    counts=Counter((o['layer'],o['type']) for o in source)
    save('V01_source.dxf',source)
    table(out/'V01_layers.csv',[['源图层','图元','对象数','用途'],*[[a,b,c,{'FRAME':'图框，隔离','CHECK':'控制点，隔离','CONTOUR':'保留线'}[a]] for (a,b),c in counts.items()]])
    lesson(1,['V01_source.dxf','V01_layers.csv'],'按 CAD 层名和图元类型清点，并划分参与对象。',f'{len(counts)} 层，共 {len(source)} 个对象，地形线 {counts["CONTOUR","polyline"]} 条。','主层与子层映射要在实际导入后查看。')
    table(out/'V02_controls.csv',[['点号','源X','源Y','控制X','控制Y','变换X','变换Y','残差'],*[[j,*a,*b,*calc(a),e] for j,(a,b),e in zip('ABC',controls,resids)]])
    save('V02_transformed.dxf',[obj('SCALED',[(*calc(p),p[2]) for p in o['vertices']]) for o in base])
    lesson(2,['V02_controls.csv','V02_transformed.dxf'],'两点定二维相似变换，第三点独立验算。',f'比例 {scale:g}，逆时针旋转 {rot:.4f}°，C 点残差 {resids[2]:.4g}。','仅演示平面相似变换，Z 不随之缩放。')
    # Controlled spline discretization and defect isolation.
    ctrl=[(0,5,start),(16,57,start),(59,1,start),(80,44,start)]
    curve=[bezier(ctrl,j/n) for j in range(n+1)]
    errors=[dist(bezier(ctrl,(j+0.5)/n),[(a+b)/2 for a,b in zip(u,v)]) for j,(u,v) in enumerate(edges(curve))]
    require(curve[0]==ctrl[0] and curve[-1]==ctrl[-1])
    save('V03_chords.dxf',[obj('CHORDS',curve)])
    table(out/'V03_chords.csv',[['起始参数','终止参数','参数中点与弦中点偏差'],*[[i/n,(i+1)/n,e] for i,e in enumerate(errors)]])
    lesson(3,['V03_chords.dxf','V03_chords.csv'],'将一段三次夹持样条离散为三维多段线。',f'{n+1} 个点，中点偏差最大值 {max(errors):.6g}。','单段贝塞尔样条。中点抽查不等同整条最大偏差，不处理任意 CAD 样条。')
    l1=[(0,0,start),(8,0,start),(8,0,start),(12,0,start)]
    dirty=[l1,list(reversed(l1[:2]+l1[3:])),[(3,-5,start+step),(3,5,start+step)],[(5,2,start),(9,7,start),(5,7,start),(9,2,start)]]
    result,zero,dups,faults=cleanup(dirty)
    require((zero,dups,len(faults))==(1,1,2))
    table(out/'V04_input.csv',[['源线','序号','X','Y','Z'],*[[i,j,*p] for i,l in enumerate(dirty,1) for j,p in enumerate(l,1)]])
    table(out/'V04_flags.csv',[['保留线 A','保留线 B','X','Y','现象'],*[[i,j,x,y,'自相交' if i==j else '两线相交'] for i,j,x,y in faults]])
    save('V04_flagged.dxf',[obj('AFTER_CLEAN',p) for p in result]+[obj('CHECK_XY',[(x,y,start)],'point') for i,j,x,y in faults])
    lesson(4,['V04_input.csv','V04_flagged.dxf','V04_flags.csv'],'清掉连续重复点和逆序重复线，把剩余交点单列。',f'去掉 {zero} 个点、{dups} 条重复线，保留 {len(faults)} 处待查。','只检测样例的严格平交。标记点 Z 用作显示，不据此改地形。')
    first=[(0,0,start),(10,0,start)]
    choices=[[(11,0,start),(20,0,start)],[(10.6,0,start+step),(15,0,start+step)],[(11,0.4,start),(11,9,start)],[(13,0,start),(15,0,start)]]
    rec=[join_check(first,line,1.5,12) for line in choices]
    require([q[0] for q in rec]==[True,False,False,False])
    save('V05_gaps.dxf',[obj('BASE',first),*[obj('TRY_'+str(i),p) for i,p in enumerate(choices,1)]])
    save('V05_joined.dxf',[obj('JOINED',first+choices[0]),*[obj('REVIEW',p) for p in choices[1:]]])
    table(out/'V05_decisions.csv',[['候选','三维端距','处理'],*[[j,dist(first[-1],p[0]),r[1]] for j,(p,r) in enumerate(zip(choices,rec),1)]])
    lesson(5,['V05_gaps.dxf','V05_joined.dxf','V05_decisions.csv'],'比较标高、断口距离和两端延伸方向。',f'四条候选中只连接 {sum(s for s,t in rec)} 条，另有三条留待检查。','只作有方向的单断口连接，样例的阈值不用于真实地形。')
    save('V06_flat.dxf',base)
    save('V06_assigned.dxf',enriched)
    table(out/'V06_marker.csv',records(report))
    lesson(6,['V06_flat.dxf','V06_assigned.dxf','V06_marker.csv'],'按向东标志线的严格交次重设每条线全部顶点。',f'{len(report)} 条线，高程从 {start:g} 到 {cols[-1][0][2]:g}。','只处理单调区段。遇到山脊、谷底或回穿，先拆分并核对已知点。')
    fs=list(triangles(cols));xy=sum(orient(*f)/2 for f in fs)
    val=query(fs,(50,30));require(xy==4800 and abs(val-(start+2.5*step))<1e-8)
    def mesh(sets,name='SURFACE'):return [obj(name,f,'triangle') for f in sets]
    save('V07_surface.dxf',mesh(fs))
    table(out/'V07_samples.csv',[['X','Y','内插Z','解析Z','残差'],*[[x,y,query(fs,(x,y)),start+x*step/20,query(fs,(x,y))-(start+x*step/20)] for x,y in [(0,30),(20,15),(40,30),(60,45),(80,30),(50,30),(23,31)]]])
    lesson(7,['V07_surface.dxf','V07_samples.csv'],'由成列的三维线建立地形网，从面片重心坐标插值。',f'25 点、{len(fs)} 片，投影面积 {xy:g}，点 (50,30) 高程 {val:g}。','限规则五列，三角形对角线可与软件不同。')
    gap=fs[:10]+fs[12:];bad=gap+[gap[2]]
    edge0,edge1,edge2=(edge_stats(t) for t in (bad,gap,fs))
    require(edge1==(20,0) and edge2==(16,0) and edge0[1]>0)
    save('V08_gap.dxf',mesh(gap));save('V08_filled.dxf',mesh(gap+fs[10:12]))
    save('V08_patch.dxf',mesh(fs[10:12],'VERIFIED_PATCH'))
    table(out/'V08_edges.csv',[['状态','片数','开放边数','关联多于两片的边数'],*[[k,len(t),*edge_stats(t)] for k,t in (('带重复片',bad),('去重后',gap),('恢复已知缺片',fs))]])
    lesson(8,['V08_gap.dxf','V08_patch.dxf','V08_filled.dxf','V08_edges.csv'],'统计开放边和多重边，用已知原片修复模拟缺口。',f'洞口修复后开放边 {edge1[0]} → {edge2[0]}，多重边 {edge0[1]} → 0。','地表外圈保留。无依据的孔不能据此封堵，未做任意网格自交求解。')
    sparse=list(triangles(cols[::2]));test=[(x,y) for x in xs[1::2] for y in ys]
    dif=[query(sparse,p)-(start+p[0]*step/20) for p in test]
    require(query(sparse,(81,30)) is None and max(map(abs,dif))<1e-8)
    save('V09_infill.dxf',[obj('SOURCE',c) for c in cols[::2]]+[obj('PREDICTED',[(x,y,query(sparse,(x,y))) for y in ys]) for x in xs[1::2]])
    table(out/'V09_holdout.csv',[['X','Y','重建值','与留出值之差'],*[[*p,query(sparse,p),d] for p,d in zip(test,dif)],[81,30,'范围外','不外推']])
    lesson(9,['V09_infill.dxf','V09_holdout.csv'],'每隔一条留出验证，剩余三条成面后回算。',f'留出 {len(test)} 点，最大误差 {max(map(abs,dif)):.3g}。范围外没有估值。','理想平面对照。加密的线不可作为新增实测值。')
    choices=[o for o in source if o['type']=='polyline' and fnmatchcase(o['layer'].upper(),'CONT*')]
    require(len(choices)==5)
    save('V10_selection.dxf',choices)
    lesson(10,['V01_source.dxf','V10_selection.dxf','V01_layers.csv'],'按层名通配式 CONT* 和多段线类型共同过滤。',f'{len(source)} 选 {len(choices)}，保留 25 个顶点。','这里演示 ASCII 层名匹配，软件中的文字属性、控制符另核。')
    grid=[list(col) for col in cols];p=grid[2][2];grid[2][2]=(*p[:2],p[2]+bump)
    sm=[list(c) for c in grid]
    for i in range(1,4):
        for j in range(1,4):
            z=0.5*grid[i][j][2]+sum(grid[i+a][j+b][2] for a,b in ((-1,0),(1,0),(0,-1),(0,1)))/8
            sm[i][j]=(*grid[i][j][:2],z)
    save('V71_input.dxf',mesh(triangles(grid),'NOISY'))
    save('V71_filtered.dxf',mesh(triangles(sm),'FILTERED'))
    cont=list(contour_segments(list(triangles(sm)),[start+(i+0.5)*step for i in range(4)]))
    save('V71_contours.dxf',cont)
    table(out/'V71_nodes.csv',[['X','Y','扰动后','平滑后','原平面'],*[[*a,b[2],c[2]] for x,y,z in zip(grid,sm,cols) for a,b,c in zip(x,y,z)]])
    profile=lambda cc:[c[2][2] for c in cc]
    graph(out/'V71_compare.svg',cols,profile(grid),profile(sm),ctrl,curve)
    lesson(71,['V71_input.dxf','V71_filtered.dxf','V71_contours.dxf','V71_nodes.csv','V71_compare.svg'],'给中点引入已知偏差，保留边界做一次四邻域平滑，再按标高截线。',f'中心偏差由 {bump:g} 降为 {sm[2][2][2]-p[2]:g}，生成 {len(cont)} 段等值线。','扰动会向邻点传播。未经测量核实不能用平滑结果改写原点。')
    return lessons

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    modes=ap.add_subparsers(dest='mode',required=True)
    r=modes.add_parser('demo');r.add_argument('out',type=Path)
    r.add_argument('--contour-dir');r.add_argument('--step',type=float,default=5);r.add_argument('--start',type=float,default=100)
    r.add_argument('--segments',type=int,default=32);r.add_argument('--bump',type=float,default=3)
    m=modes.add_parser('mark',help='按有向线段交次输出新 DXF 及 CSV。')
    m.add_argument('input',type=Path);m.add_argument('out',type=Path)
    m.add_argument('--layer')
    m.add_argument('--marker',nargs=4,type=float,required=True,metavar=('X1','Y1','X2','Y2'))
    m.add_argument('--start',type=float,required=True);m.add_argument('--step',type=float,required=True)
    m.add_argument('--tol',type=float,default=1e-7)
    m.add_argument('--replace-z',action='store_true');m.add_argument('--only-hit',action='store_true')
    params=vars(ap.parse_args())
    mode=params.pop('mode');out=params.pop('out')
    try:
        if mode=='demo':
            for k,v in run(out,params).items():print(f"V{k:02} {v['check']}")
        else:
            inputs=get_lines(params.pop('input'),params.pop('layer'))
            params['replace']=params.pop('replace_z');params['partial']=params.pop('only_hit')
            lines,rows,miss=assign(inputs,**params)
            out.mkdir(parents=True,exist_ok=False)
            dxf(out/'elevated.dxf',lines)
            table(out/'hits.csv',records(rows))
            table(out/'skipped.csv',[['未命中源线序号'],*[[n] for n in miss]])
            (out/'settings.json').write_text(json.dumps(params,indent=2)+'\n',encoding='utf8')
            print(f'新建 {len(lines)} 条 CONTOUR 线。未命中 {len(miss)} 条。只含处理的几何，不保留其他对象。')
    except (OSError,ValueError,TypeError) as exc:
        ap.error(str(exc))

if __name__=='__main__':main()

