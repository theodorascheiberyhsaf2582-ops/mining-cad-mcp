"""Read a same-stem HintCAD PM + 3DR set, no CAD process, no project-file execution."""
from __future__ import annotations
import bisect
import csv
import math
import os
from pathlib import Path
import stat
import hashlib
import json
from collections import Counter

MIB=1024*1024
LIMIT=20000
def need(value,reason):
    if not value:raise ValueError(reason)

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,"sha256").hexdigest()

def file(p,limit):
    p=Path(p)
    need(p.is_absolute() and '..' not in p.parts and not str(p).startswith(('//','\\\\'))
         and p.resolve(strict=True)==p,"需使用本机绝对路径和普通文件。")
    need(not any(x.is_symlink() or getattr(x,'is_junction',lambda:False)() or
                 getattr(x.lstat(),'st_file_attributes',0)&0x400 for x in [p,*p.parents]),"不接受链接或重解析点。")
    st=p.stat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=limit*MIB,"输入须为单链接普通文件且不超过容量限制。")
    return p

def sources(p):
    p=file(p,16)
    need(p.suffix.lower() in (".pm",".prj",".3dr"),"请选择含 PM 和 3DR 的同名主线文件。")
    ext={"pm":16,"prj":2,"3dr":64,"zdm":8,"sta":8,"dmx":8,"hdm":256,"tf":64,"sup":16,"wid":32}
    out={}
    for x in p.parent.iterdir():
        k=x.suffix[1:].lower()
        if x.stem.casefold()==p.stem.casefold() and k in ext:
            need(k not in out,"存在重名的同类道路文件。")
            out[k]=file(x,ext[k])
    need({"pm","3dr"}<=out.keys(),"同目录至少需要同名 PM 平面线形和 3DR 设计横断面。不能只靠项目名或二维图推测高程。")
    return out

def nums(line,n=None):
    vals=list(map(float,line.split()))
    need((n is None or len(vals)==n) and all(math.isfinite(v) and abs(v)<=1e12 for v in vals),"字段缺失或含非有限数值。")
    return vals

def lines(p):
    with p.open('rb') as f:
        for raw in f:
            need(len(raw)<8*MIB,"单行超过上限。")
            raw=raw.removeprefix(b'\xef\xbb\xbf').strip()
            if raw and not raw.startswith(b"//"):yield raw.decode("ascii")

def header(it,suffix):
    start=next(it,"")
    need(start.startswith('HINTCAD') and start.endswith(suffix),"纬地数据类型不匹配，缺少 "+suffix+" 头。")
    return start

def read_plan(pm):
    it=lines(pm)
    header(it,"_PM_SHUJU_PM")
    block=next(it).split()
    need(len(block)==4 and 1<=int(block[0])<=LIMIT and block[1:3]==["NULL","NULL"],
         "仅支持连续桩号的直线和圆曲线 PM，断链或其他格式须另核。")
    first=nums(next(it),6)
    parts=[]
    kinds=Counter()
    for i in range(int(block[0])):
        sign,b0,declared,b1,r,r1,kind=nums(next(it),7)
        sy,sx,_,_,ey,ex,cy,cx=nums(next(it),8)
        s,t,az,az_end=nums(next(it),4)
        need(t>s and abs(abs(declared)-(t-s))<1e-5 and b0==b1==0 and kind in (1,3),
             f"第 {i+1} 个线元缺失或含缓和曲线，不能按折线简化。")
        k=0.
        if kind==3:
            need(r>0 and r==r1 and sign in (-1,1),"不支持该半径或转向。")
            k=sign/r
            need(abs(math.dist((sx,sy),(cx,cy))-r)<1e-4,"圆心至起点的距离与半径不符。")
        kinds['line' if k==0 else 'right_arc' if k>0 else 'left_arc']+=1
        if parts:
            need(abs(s-parts[-1][1])<1e-5 and math.hypot(sx-last[0],sy-last[1])<1e-5
                 and abs(math.remainder(az-last[2],math.tau))<1e-5,"线元有断链或不连续。")
        else:
            need(abs(s-first[1])<1e-5 and math.hypot(sx-first[5],sy-first[4])<1e-5,"PM 起点记录不一致。")
        part=(s,t,sx,sy,az,k)
        x,y,a=at(part,t)
        need(math.hypot(x-ex,y-ey)<1e-5 and abs(math.remainder(a-az_end,math.tau))<1e-5,
             f"第 {i+1} 个线元终点或切线方位核对失败。")
        last=(ex,ey,az_end)
        parts.append(part)
    rest=list(it)
    need(not rest or (len(rest)==1 and not any(nums(rest[0]))),"PM 存在未识别尾段或断链。")
    return parts,dict(kinds)

def at(part,station):
    s,t,x,y,az,k=part
    d=max(0.,min(t-s,station-s))
    h=k*d/2.
    chord=2*math.sin(h)/k if k else d
    return x+chord*math.sin(az+h),y+chord*math.cos(az+h),az+2*h

def read_zdm(p):
    it=lines(p)
    header(it,"_ZDM_SHUJU")
    n=int(next(it))
    rows=[nums(x,5) for x in it]
    need(2<=len(rows)==n<=LIMIT and all(a[0]<b[0] for a,b in zip(rows,rows[1:]))
         and all(r>=0 and x==y==0 for _,_,r,x,y in rows),"纵断点、半径或曲线形式不支持。")
    stations=[r[0] for r in rows]
    slopes=[(b[1]-a[1])/(b[0]-a[0]) for a,b in zip(rows,rows[1:])]
    bends=[]
    for i,(s,h,r,*_) in enumerate(rows):
        delta=slopes[i]-slopes[i-1] if 0<i<len(rows)-1 else 0.
        bends.append((s,r,delta,r*abs(delta)/2.))
    need(all(a[0]+a[3]<=b[0]-b[3]+.0001 for a,b in zip(bends,bends[1:])),"竖曲线发生交叠，需单独复核。")
    def z(st):
        need(stations[0]-.00001<=st<=stations[-1]+.00001,"设计横断面超出纵断覆盖。")
        i=max(0,min(len(slopes)-1,bisect.bisect_right(stations,st)-1))
        value=rows[i][1]+slopes[i]*(st-stations[i])
        for s,r,delta,half in bends[i:i+2]:
            if abs(st-s)<half:value+=math.copysign((half-abs(st-s))**2/(2*r),delta)
        return value
    return z,n

def half(line,side):
    values=nums(line)
    count=int(values[0])
    need(4<=count<=512 and count==values[0] and len(values)==2*count+1,"3DR 半幅点数不一致。")
    pts=list(zip(values[1::2],values[2::2]))
    # This supported variant explicitly repeats the central crown before the lane and shoulder.
    need(pts[0][0]==0 and pts[1]==pts[0] and pts[2][0]*side>0 and pts[3][0]*side>pts[2][0]*side,
         "3DR 需为双中点、行车道边、路肩边的已核格式。")
    pts=pts[1:]
    need(all((b[0]-a[0])*side>=0 and a!=b for a,b in zip(pts,pts[1:])),"3DR 左右符号、点序或重复点异常。")
    return pts

def position(row,p):
    d,z=p
    return (row["x"]+d*row["nx"],row["y"]+d*row["ny"],z)

def read_design(files):
    plan,kinds=read_plan(files['pm'])
    starts=[x[0] for x in plan]
    vertical,n=(read_zdm(files['zdm']) if 'zdm' in files else (None,0))
    it=lines(files["3dr"])
    header(it,"_HDM_SHUJU")
    rows=[]
    err=0.
    for line in it:
        s,=nums(line,1)
        need(len(rows)<LIMIT and (not rows or rows[-1]['s']<s) and starts[0]-1e-5<=s<=plan[-1][1]+1e-5,
             "3DR 桩序、覆盖或桩数超限。")
        idx=max(0,bisect.bisect_right(starts,s)-1)
        x,y,a=at(plan[idx],s)
        l,r=half(next(it),-1),half(next(it),1)
        h=l[0][1]
        need(abs(h-r[0][1])<1e-6,"两侧设计中线高程不一致。")
        if vertical:
            err=max(err,abs(vertical(s)-h))
            need(err<=.002,f"3DR 与纵断设计高程不符，桩号 {s:g}。")
        rows.append(dict(s=s,x=x,y=y,z=h,az=a,nx=math.cos(a),ny=-math.sin(a),left=l,right=r))
    need(len(rows)>1 and abs(rows[0]["s"]-starts[0])<1e-5 and abs(rows[-1]["s"]-plan[-1][1])<1e-5,
         "3DR 未覆盖 PM 全线，请勿跨缺失区间拼接。")
    total=sum(len(r[side]) for r in rows for side in ('left','right'))
    need(total<=480000,"设计断面点数超出 48 万，请分项目处理。")
    check=dict(elements=len(plan),plan=kinds,zdm_count=n,zdm_max_m=err if vertical else None,
               station_count=len(rows),first=rows[0]["s"],last=rows[-1]["s"],
               plan_m=plan[-1][1]-starts[0],chord_m=math.fsum(math.hypot(a["x"]-b["x"],a["y"]-b["y"]) for a,b in zip(rows,rows[1:])),
               spatial_chord_m=math.fsum(math.dist([a[k] for k in 'xyz'],[b[k] for k in 'xyz']) for a,b in zip(rows,rows[1:])),
               source_points=total+2*len(rows),shared_vertices=total-len(rows))
    if "sta" in files:
        sta=lines(files["sta"]);header(sta,"_STA_SHUJU")
        for r,line in zip(rows,sta,strict=True):
            need(abs(r['s']-nums(line,2)[0])<=.000501,"STA 桩号与 3DR 不对应。")
        check['sta_verified']=True
    if 'tf' in files:
        tf=lines(files['tf']);header(tf,"_TF_SHUJU")
        maximum=0.
        for r,line in zip(rows,tf,strict=True):
            c=nums(" ".join(line.split()[:12]),12)
            need(len(c)>=12 and abs(c[0]-r['s'])<=.000501,"TF 桩号不对应。")
            for j,side in enumerate(('left','right')):
                for ix,base in [(2,4),(-1,8)]:
                    x,z=r[side][ix]
                    maximum=max(maximum,abs(abs(x)-abs(c[base+j])),abs(z-c[base+2+j]))
        need(maximum<.002,"TF 路缘或坡端与 3DR 不匹配。")
        check['tf_max_m']=maximum
    return rows,check

def ground(files,rows,check):
    """Read original *increments*, compare at the actual design end, do not extend surfaces."""
    check.update(ground_checked=False,open_ends=[],beyond_ground=[])
    if not {"dmx","hdm"}<=files.keys():return
    dmx,hdm=lines(files["dmx"]),lines(files['hdm'])
    header(dmx,"_DMX_SHUJU");header(hdm,"_HDM_SHUJU")
    count=0
    closed=0
    maximum=0.
    for row in rows:
        st,z=nums(next(dmx),2)
        s,=nums(next(hdm),1)
        need(abs(s-row["s"])<=.000501 and abs(st-row['s'])<=.000501,"DMX 或 HDM 的桩序与 3DR 不一致。")
        row['ground_z']=z
        for side,sign in (("left",-1),("right",1)):
            cells=nums(next(hdm))
            need(1<=cells[0]<=60000 and cells[0]*2+1==len(cells),"HDM 半幅增量数量异常。")
            count+=int(cells[0])
            reach,zend=row[side][-1];reach=abs(reach)
            x=0.;h=z;at_end=None;line=[[0.,h]]
            for dx,dh in zip(cells[1::2],cells[2::2]):
                need(dx>=0,"HDM 不是正向增量记录。")
                if at_end is None and x<=reach<=x+dx and dx>0:
                    at_end=h+(reach-x)*dh/dx
                x+=dx;h+=dh
                if x<reach+6 or len(line)<2:line.append([x*sign,h])
                elif abs(line[-1][0])<reach+6:line.append([x*sign,h])
            row[side+'_ground']=line
            if at_end is None:
                check["beyond_ground"].append([row['s'],side])
                continue
            gap=at_end-zend
            row[side+'_gap']=gap
            if abs(gap)>.002:
                check["open_ends"].append(dict(station=row['s'],side=side,offset=sign*reach,
                       design_z=zend,ground_z=at_end,gap_m=gap))
            else:closed+=1;maximum=max(maximum,abs(gap))
    need(not next(dmx,None) and not next(hdm,None),"地面线末尾存在额外桩号。")
    check.update(ground_checked=True,ground_increments=count,closed_ends=closed,closed_max_m=maximum)

def labels(rows,check,path=None):
    """Optional local survey labels. Only labels, no offsets, may be copied after a per-vertex match."""
    sections=None
    if path:
        path=file(path,96)
        sections=json.loads(path.read_bytes())["sections"]
        need(len(sections)==len(rows),"注记断面数与 3DR 不对应。")
    maximum=0.
    half_count=Counter()
    for i,row in enumerate(rows):
        if sections:
            r=sections[i]
            errs=[abs(row['s']-r['s']),math.dist([row['x'],row['y']],[r['x'],r['y']]),abs(row['z']-r["z_center"])]
            need(all(math.isfinite(x) and x<1.e-5 for x in errs),"注记站点与主线不匹配。")
            maximum=max(maximum,*errs)
        for side in ('left','right'):
            line=row[side]
            # Assign each edge its own category; a vertical wall is not a duplicate point.
            classes=['surface','shoulder']
            if sections:
                src=sections[i][side]
                need(len(line)==len(src['points'])==len(src['features']) and
                     src["features"][:3]==['center','lane_edge','shoulder_edge'],"断面注记点序异常。")
                for (x,z),p in zip(line,src["points"]):
                    err=math.dist((abs(x),z),p)
                    need(err<=1.e-5,"断面注记与 3DR 逐点不符。")
                    maximum=max(maximum,err)
                half_count[src["end_state"]]+=1
                if "ground_z" in row and side+"_gap" in row:
                    need((abs(row[side+"_gap"])<.002)==(src['end_state']=='daylight'),"止坡注记与原地面核验不一致。")
                for j,name in enumerate(src['features'][3:],3):
                    a,b=src['points'][j-1:j+1]
                    wall=any(min(math.dist(a,w['foot'])+math.dist(b,w['top']),
                                 math.dist(b,w['foot'])+math.dist(a,w['top']))<2.e-5 for w in src["support_segments"])
                    if wall:group='wall'
                    elif name.startswith("ditch"):group='ditch'
                    elif name in ("bench_end","retaining_platform_outer"):group='bench'
                    elif name in ("wall_face_top","wall_ground","retaining_face_foot"):group='wall'
                    else:group='cut' if b[1]>a[1] else 'fill'
                    classes.append(group)
            else:
                for j,((x,z),(xx,zz)) in enumerate(zip(line[2:],line[3:]),3):
                    dh=zz-z;dx=abs(xx-x)
                    if abs(dh)<1.e-6 and dx>.005:group='bench'
                    elif dx<=abs(dh)*.25:group='steep'
                    else:group='cut' if dh>0 else 'fill'
                    classes.append(group)
            row[side+'_types']=classes
    check['labels_verified']=bool(sections)
    if sections:check.update(label_max_error_m=maximum,half_states=dict(half_count))

def parse(p,annotations=None):
    src=sources(p)
    if annotations:src['annotations']=file(annotations,96)
    snap={k:sha(v) for k,v in src.items()}
    try:
        rows,checks=read_design(src)
        ground(src,rows,checks)
        labels(rows,checks,annotations)
    except (StopIteration,TypeError,KeyError,IndexError,OverflowError) as exc:
        raise ValueError("道路数据截断、未知格式或注记错配。") from exc
    need(all(sha(src[k])==v for k,v in snap.items()),"读取期间来源发生了变化。")
    checks["input_sha256"]=snap
    return rows,checks
