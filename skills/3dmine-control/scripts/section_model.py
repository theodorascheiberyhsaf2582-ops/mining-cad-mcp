"""Parallel vertical section lofts for 3DMine design v2. Standard library only.

All geometry uses exact rationals from finite decimal input. Only the DXF, SVG
and presentation values are rounded. No extrapolation or sample estimation.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import io
import itertools
import json
import math
import re
import sys
import tempfile
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction as F
from html import escape
from pathlib import Path

SCHEMA = "3dmine-sections/1"
HEAD = {
    "report": "项目 记录值 单位",
    "stations": "版次 线号 站距m 起E 起N 终E 终N 检查里程m 检查标高m 实测E 实测N 实测Z 来源",
    "domains": "版次 域号 物料 物料依据 赋值法 品位% 品位依据 密度t/m³ 密度依据 类别 类别依据 端部依据",
    "contours": "版次 域号 线号 点号 里程m 标高m 原断面积m² 来源",
    "checks": "版次 域号 检查点号 E N Z 界面 来源",
}
BLOCK_HEADER = ("矿岩块段 块号 块心东（m） 块心北（m） 块心高（m） 东向长度（m） 北向长度（m） "
                "垂直厚度（m） 物料 块品位（%） 体积质量（t/m³） 资源类别").split()
BLOCK_KEYS = "id x y z dx dy dz material grade_pct density category".split()
INFO = {"矿区名称":"name", "平面坐标系":"crs", "高程基准":"z_datum", "矿种":"mineral",
        "计价组分":"component", "品位与密度基准":"grade_basis", "资源估算基准日":"model_date",
        "模型统计范围":"model_scope"}
TOTALS = {"模型原矿总量":("t","ore_t"), "模型废石总量":("t","waste_t"),
          "模型原矿平均品位":("%","ore_grade_pct")}
ZERO = F(0)
ONE = F(1)
MM = F(1,1000)


def need(ok, why):
    if not ok:
        raise ValueError(why)


def fields(obj, names, where):
    need(isinstance(obj,dict) and set(obj)==set(names.split()), where + " 字段不符，应为 " + names)


def label(s, where):
    need(isinstance(s,str) and 0<len(s)<=240 and s.strip()==s and s.isprintable()
         and s[0] not in "=+-@'" and s.casefold() not in
         {"待核","待补","待定","无","未定","未核","未知","缺","不详","暂无","n/a","none","null","—","?","？"},
         where+" 缺少明确文字、依据或含非法前缀")
    return s


def ident(s, where):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,15}",label(s,where)),where+" 需短编号")
    return s


def num(s, where, places=6):
    need(type(s) in (str, int, Decimal) and re.fullmatch(
        r"-?(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,"+str(places)+r"})?", str(s)), where+" 需有限十进制数")
    return F(s)


def exact(q):
    """Decimal accepted without rounding by the current design CSV reader."""
    s = format(Decimal(q.numerator)/Decimal(q.denominator),"f")
    need(F(s)==q and F(str(float(s)))==q, "块坐标、尺寸或属性超出设计表无损精度，请核对坐标和单位")
    return s


def display(x):
    if x is None:
        return ""
    return format(float(x),".13g") if isinstance(x,F) else x


def dump(path, value):
    path.write_bytes((json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False,
                                default=lambda q:str(q))+"\n").encode("utf-8"))


def table(path, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f,lineterminator="\r\n")
        for r in rows:
            w.writerow([display(x) for x in r])


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, cap=8*1024**2):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=cap,
         path.name+" 需普通本地小文件")
    return path.read_bytes()


def unique(items):
    obj = {}
    for k,v in items:
        need(k not in obj,"JSON 键重复 "+k[:60])
        obj[k] = v
    return obj


def reject(s):
    raise ValueError("非有限值 "+s)


def load(raw):
    return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique,
                      parse_float=Decimal,parse_constant=reject)


def sources(cfg):
    raw = read(cfg, 65536)
    c = load(raw)
    fields(c,"schema revision project crs z_datum axes unit terminal registration reviewer "
             "length_m max_step_m grid files levels","配置")
    need(c["schema"]==SCHEMA and c["axes"]=="E,N,Z" and c["unit"]=="m" and
         c["terminal"]=="封至首末剖面" and c["registration"]=="沿线实距与真实标高",
         "核对版本、坐标轴序、单位、配准与封端规则")
    for k in ("revision","project","crs","z_datum","reviewer"):
        label(c[k],k)
    fields(c["files"]," ".join(HEAD),"资料")
    tables, paths, seen = {}, {cfg:digest(raw)}, set()
    for k,header in HEAD.items():
        rec = c["files"][k]
        fields(rec,"name sha256",k)
        name = label(rec["name"],k)
        need(re.fullmatch(r"[\w -]+\.csv",name) and name.casefold() not in seen,
             k+" 需同目录唯一 CSV 文件名")
        seen.add(name.casefold())
        p = cfg.parent/name
        data = read(p)
        need(digest(data)==rec["sha256"],name+" 与已登记的来源摘要不符")
        paths[p] = rec["sha256"]
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"),newline=""),strict=True))
        need(rows and rows[0]==header.split(), name+" 表头或单位错误")
        for i,row in enumerate(rows[1:],2):
            why = f"{name} 第{i}行"
            need(len(row)==len(rows[0]) and all(v==v.strip() and v.isprintable() for v in row),
                 why+" 字段数、空格或换行异常")
            if k!="report":
                need(row[0]==c["revision"],why+" 版次不符")
        tables[k] = rows[1:]
    return c, tables, paths


def metadata(c, rows):
    values, report, totals = {}, {}, {}
    for field,v,u in rows:
        need(field and field not in values,"地质表字段为空或重复 "+field)
        values[field]=(v,u)
    for title,key in INFO.items():
        need(title in values and values[title][1]=="文本", "地质表缺 "+title+" 或单位错误")
        report[key] = label(values[title][0],title)
    datetime.date.fromisoformat(report["model_date"])
    need((report["name"],report["crs"],report["z_datum"])==(c["project"],c["crs"],c["z_datum"])
         and values.get("剖面版次")==(c["revision"],"文本")
         and values.get("剖面坐标顺序")==("E,N,Z","文本") and values.get("剖面长度单位")==("m","文本"),
         "地质表与配置的项目、坐标、基准、版次或单位不一致")
    for title,(unit,key) in TOTALS.items():
        if title in values:
            v,u = values[title]
            need(u==unit,title+" 单位错误")
            totals[key]=num(v,title,10)
            need(totals[key]>=0 and (key!="ore_grade_pct" or totals[key]<=100),
                 title+" 数值异常")
    return report,totals


def attributes(rows):
    need(1<=len(rows)<=20,"需要 1 至 20 个域")
    props = {}
    for line,r in enumerate(rows,2):
        _,d,mat,ms,method,g,gs,rho,rs,cat,cs,end = r
        ident(d,"域号")
        need(d.casefold() not in {k.casefold() for k in props}, "域号重复 "+d)
        need(mat in ("ore","waste"),d+" 物料需明确 ore 或 waste")
        label(ms,d+" 物料依据")
        label(end,d+" 封端依据")
        need(method in ("整域常值","未赋值"),d+" 赋值法不受支持")
        if method=="未赋值":
            need(not any((g,gs,rho,rs,cat,cs)), d+" 未赋值域的属性及依据应留空")
            grade = density = None
        else:
            for val,n in [(gs,"品位依据"),(rs,"密度依据"),(cs,"类别依据"),(cat,"类别")]:
                label(val,d+" "+n)
            grade,density = num(g,d+" 品位"),num(rho,d+" 密度")
            need(0<=grade<=100 and density>0,d+" 品位或密度越界")
        props[d] = dict(material=mat,grade_pct=grade,density=density,category=cat,
                        method=method,source_row=line,refs=dict(material=ms,grade=gs,density=rs,
                                                               category=cs,terminal=end))
    return props


def add(a,b):
    return tuple(x+y for x,y in zip(a,b))


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def mul(w,a):
    return tuple(w*x for x in a)


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def cross(a,b):
    x,y,z=a
    u,v,w=b
    return y*w-z*v,z*u-x*w,x*v-y*u


def det(a,b):
    return a[0]*b[1]-a[1]*b[0]


def edges(p):
    return zip(p,p[1:]+p[:1])


def area(p):
    return sum(det(a,b) for a,b in edges(p))/2


def fan(p):
    return [(p[0],a,b) for a,b in zip(p[1:],p[2:])]


def volume(faces):
    return sum(dot(a,cross(b,c)) for face in faces for a,b,c in fan(face))/6


def plane(face):
    p,q,r=face[:3]
    return cross(sub(q,p),sub(r,p)),p


def signed(pt, boundary):
    n,p=boundary
    return dot(n,sub(pt,p))


def closed(tris, d):
    count=Counter()
    vertices=set()
    for t in tris:
        need(any(plane(t)[0]),d+" 零面积三角面")
        vertices.update(t)
        count.update(edges(t))
    need(all(v==1 and count[b,a]==1 for (a,b),v in count.items())
         and len(vertices)-len(count)//2+len(tris)==2,d+" 开边、非流形或方向异常")
    v=volume(tris)
    need(v>0,d+" 闭壳方向或体积异常")
    return v


def hull(points, normal):
    """Outward convex cap in a cyclic projection, discarding collinear points."""
    k = max(range(3),key=lambda i:abs(normal[i]))
    a,b = (k+1)%3,(k+2)%3
    pts = sorted(set(points),key=lambda p:(p[a],p[b]))
    def half(seq):
        h=[]
        for p in seq:
            while len(h)>1 and cross(sub(h[-1],h[-2]),sub(p,h[-2]))[k]<=0:
                h.pop()
            h.append(p)
        return h[:-1]
    ring=half(pts)+half(reversed(pts))
    return ring if normal[k]>0 else ring[::-1]


def clip(faces, boundary):
    """Keep n·(point-origin)<=0, with outward face winding."""
    if not faces:
        return []
    scores={p:signed(p,boundary) for p in set(itertools.chain.from_iterable(faces))}
    if min(scores.values())>=0:
        return []
    if max(scores.values())<=0:
        return faces
    new,rim=[],set()
    for face in faces:
        poly=[]
        for a,b in edges(face):
            x,y=scores[a],scores[b]
            if x<=0:
                poly.append(a)
                if x==0:
                    rim.add(a)
            if x*y<0:
                q=add(a,mul(x/(x-y),sub(b,a)))
                poly.append(q)
                rim.add(q)
        if len(poly)>=3:
            new.append(poly)
    cap=hull(rim,boundary[0])
    need(len(cap)>=3,"截面不足三点")
    return new+[cap]


def bounds(pts):
    return tuple((min(col),max(col)) for col in zip(*pts))


def separate(box,other):
    return any(a>=d or b<=c for (a,b),(c,d) in zip(box,other))


def intersect(faces,planes):
    for boundary in planes:
        faces=clip(faces,boundary)
        if not faces:
            return ZERO
    v=volume(faces)
    need(v>0,"裁切多面体方向或体积异常")
    return v


def box_planes(box):
    for i,ends in enumerate(box):
        for n,x in zip((-1,1),ends):
            yield tuple(n if i==j else 0 for j in range(3)),tuple(x if i==j else 0 for j in range(3))


def convex(poly,tag):
    need(3<=len(poly)<=32 and len(set(poly))==len(poly),tag+" 重复点或点数异常")
    for a,b in edges(poly):
        vec=sub(b,a)
        need(dot(vec,vec)>=MM**2 and all(det(vec,sub(p,a))>0 for p in poly if p not in (a,b)),
             tag+" 要求逆时针严格凸圈线，排除回折、共线及短边")


class Frame:
    def __init__(self,c,rows):
        self.length=num(c["length_m"],"线长")
        step=num(c["max_step_m"],"最大允许站距")
        need(2<=len(rows)<=80 and self.length>=MM and step>=MM,"需要 2 至 80 道有效剖面")
        self.stations,self.lines,self.refs=[],[],{}
        for i,(_,key,*values,src) in enumerate(rows):
            ident(key,"线号")
            need(key.casefold() not in {k.casefold() for k in self.lines},"剖面线重复 "+key)
            label(src,key+" 配准来源")
            s,e,n,x,y,u,z,ce,cn,cz=[num(v,key) for v in values]
            a,b=(e,n),(x,y)
            if i==0:
                need(s==0,"首线站距必须为零")
                self.origin=a
                self.along=mul(ONE/self.length,sub(b,a))
                need(dot(self.along,self.along)==1,"剖面线长与实测端点不符")
                self.left=(-self.along[1],self.along[0])
            else:
                need(MM<=s-self.stations[-1]<=step,key+" 站距倒置、过小或超过批准线距")
            need(a==self.xy(s,ZERO) and b==self.xy(s,self.length),key+" 起终点与平行等长同向剖面不符")
            need(0<u<self.length and self.world(s,(u,z))==(ce,cn,cz),key+" 独立配准检查点不符")
            self.stations.append(s)
            self.lines.append(key)
            self.refs[key]=src

    def xy(self,s,u):
        return add(self.origin,add(mul(s,self.left),mul(u,self.along)))

    def world(self,s,p):
        return (*self.xy(s,p[0]),p[1])

    def local(self,p):
        delta=sub(p[:2],self.origin)
        return dot(delta,self.left),dot(delta,self.along),p[2]


def contours(rows,frame,props):
    rings=defaultdict(list)
    info={}
    data=["域号 线号 点号 里程m 标高m E N Z 原断面积m² 圈线表行 圈线依据 配准依据".split()]
    for line,(_,d,key,index,x,z,a,src) in enumerate(rows,2):
        tag=d+" "+key
        need(d in props and key in frame.lines,tag+" 未知域号或线号")
        poly=rings[d,key]
        need(len(poly)<32 and index==str(len(poly)+1),tag+" 点号需连续且从 1 起")
        p=(num(x,tag),num(z,tag))
        need(0<=p[0]<=frame.length,tag+" 里程超出端点")
        poly.append(p)
        claim=(num(a,tag+" 面积",10),label(src,tag+" 圈线依据"))
        need(info.setdefault((d,key),claim)==claim,tag+" 同圈来源或原断面积不一")
        s=frame.stations[frame.lines.index(key)]
        data.append([d,key,index,*p,*frame.world(s,p),a,line,src,frame.refs[key]])
    for d,key in itertools.product(props,frame.lines):
        poly=rings[d,key]
        tag=d+" "+key
        need(poly,tag+" 缺圈，不可跳线连接")
        convex(poly,tag)
        need(info[d,key][0]==area(poly),tag+" 原断面积与坐标面积不符")
    return rings,data


def recut(tris,s,why):
    """Intersect actual oriented mesh triangles expressed in local s,u,z.

    Ignore coplanar end caps, deduplicate common edges, and require exactly
    one degree-two ring. The diagonal splits are retained in the exported cut.
    """
    segs=set()
    for t in tris:
        if all(p[0]==s for p in t):
            continue
        pts=set()
        for a,b in edges(t):
            x,y=a[0]-s,b[0]-s
            if x==0:
                pts.add(a[1:])
            if x*y<0:
                pts.add(add(a,mul(x/(x-y),sub(b,a)))[1:])
        if len(pts)==2:
            segs.add(tuple(sorted(pts)))
    graph=defaultdict(set)
    for a,b in segs:
        graph[a].add(b)
        graph[b].add(a)
    need(graph and all(len(v)==2 for v in graph.values()),why+" 复切开边或分支")
    path=[min(graph)]
    while True:
        q=min(graph[path[-1]]-set(path[-2:-1]))
        if q==path[0]:
            break
        need(q not in path,why+" 复切回折")
        path.append(q)
    need(len(path)==len(graph),why+" 复切不止一环")
    if area(path)<0:
        path.reverse()
    for a,b in edges(path):
        need(all(det(sub(b,a),sub(q,a))>=0 for q in path),why+" 复切轮廓非凸")
    return path


def intercept(ring,u):
    hits=set()
    for a,b in edges(ring):
        if a[0]==u:
            hits.add(a[1])
        if (a[0]-u)*(b[0]-u)<0:
            hits.add(a[1]+(b[1]-a[1])*(u-a[0])/(b[0]-a[0]))
    need(hits,"检查点未落入矿体水平投影")
    return min(hits),max(hits)


def loft(d,frame,rings,outputs):
    lines=frame.lines
    stations=frame.stations
    loops=[rings[d,k] for k in lines]
    world=[[frame.world(s,p) for p in ring] for s,ring in zip(stations,loops)]
    mesh=fan(world[0])+fan(world[-1][::-1])
    segments=[]
    for i,(a,b) in enumerate(zip(world,world[1:])):
        tag=f"{d} {lines[i]}—{lines[i+1]}"
        need(len(a)==len(b),tag+" 拓扑点数不一致")
        sides=[]
        for (p,q),(u,v) in zip(edges(a),edges(b)):
            x,y=sub(q,p),sub(v,u)
            need(not any(cross(x,y)) and dot(x,y)>0,tag+" 对应边须同向平行，核对起点、绕向与配对")
            side=[q,p,u,v]
            sides.append(side)
            mesh.extend(fan(side))
        faces=[a,b[::-1],*sides]
        planes=[plane(f) for f in faces]
        need(all(signed(q,k)<=0 for q in a+b for k in planes),tag+" 站间壳非凸")
        v=closed([t for f in faces for t in fan(f)],tag)
        segments.append((d,i,bounds(a+b),faces,planes,v))
    total=closed(mesh,d)
    need(total==sum(seg[-1] for seg in segments),d+" 分段壳与整壳不闭合")
    local=[tuple(frame.local(p) for p in t) for t in mesh]
    cuts={}
    def check(s,expected,key):
        actual=recut(local,s,d+" "+key)
        # For a convex polygon, equal extreme points imply equality of the full contour.
        corners={q for j,q in enumerate(actual)
                 if det(sub(q,actual[j-1]),sub(actual[(j+1)%len(actual)],q))!=0}
        need(corners==set(expected) and area(actual)==area(expected),d+" "+key+" 复切轮廓与输入/插值不合")
        cuts[s]=actual
        for j,(u,z) in enumerate(actual,1):
            outputs["cuts"].append([d,key,s,j,u,z,*frame.world(s,(u,z)),area(actual)])
        anchors=sorted({p[0] for p in expected})
        sample=anchors+[(a+b)/2 for a,b in zip(anchors,anchors[1:])]
        for u in sorted(sample):
            floor,roof=intercept(actual,u)
            outputs["thickness"].append([d,key,s,u,*frame.xy(s,u),floor,roof,roof-floor])
        for j,(p,q) in enumerate(edges(expected),1):
            du,dz=sub(q,p)
            roof=du<0
            if du:
                angle=math.degrees(math.atan(float(-dz/du)))
                outputs["dip"].append([d,key,j,"顶" if roof else "底",*p,*q,format(angle,".7g")])
        return area(actual)
    for i,s in enumerate(stations):
        check(s,loops[i],lines[i])
    for i,(_,_,_,_,_,v) in enumerate(segments):
        s,t=stations[i:i+2]
        a,b=area(cuts[s]),area(cuts[t])
        c=check((s+t)/2,[mul(F(1,2),add(p,q)) for p,q in zip(loops[i],loops[i+1])],
                "中切"+str(i+1))
        trap=(a+b)*(t-s)/2
        simpson=(a+4*c+b)*(t-s)/6
        need(v==simpson,d+" 闭壳积分与复切棱柱公式不符")
        outputs["volumes"].append([d,lines[i],lines[i+1],t-s,a,c,b,trap,simpson,v,trap-v,str(v)])
    return dict(mesh=mesh,local=local,vol=total,segments=segments,cuts=cuts,world=world)


def compare(frame,props,models,rows,outputs):
    for i in range(len(frame.stations)-1):
        for one,two in itertools.combinations(models.values(),2):
            d,_,box,faces,_,_=one["segments"][i]
            k,_,other,_,planes,_=two["segments"][i]
            if not separate(box,other):
                need(not intersect(faces,planes),f"{d} 与 {k} 在 {frame.lines[i]} 后有体积重叠")
    ids,checked=set(),set()
    for _,d,key,x,y,z,contact,ref in rows:
        ident(key,"检查点编号")
        label(ref,"检查点依据")
        need(d in props and key.casefold() not in ids and contact in ("顶","底"),"检查点域号、点号或界面无效")
        ids.add(key.casefold())
        p=tuple(num(v,key) for v in (x,y,z))
        s,u,h=frame.local(p)
        need(0<s<frame.stations[-1] and s not in frame.stations,key+" 检查点须在相邻站间，不得使用建模原剖面")
        model=models[d]
        ring=model["cuts"].get(s) or recut(model["local"],s,key)
        low,high=intercept(ring,u)
        expect=high if contact=="顶" else low
        need(high>low and expect==h,key+" 界面检查点与复切顶底板不符或厚度为零")
        outputs["checks"].append([d,key,contact,*p,s,u,expect,expect-h,ref])
        checked.add(d)
    return checked


def overlap(box,seg,budget):
    _,_,extent,faces,planes,v=seg
    if separate(box,extent):
        return ZERO
    budget[0]+=1
    need(budget[0]<=150000,"裁切对数超过 15 万，请分区")
    if all(a<=x and b>=y for (a,b),(x,y) in zip(box,extent)):
        return v
    full=True
    for n,p in planes:
        lo=sum((ends[0] if k>0 else ends[1])*k for ends,k in zip(box,n))-dot(n,p)
        if lo>=0:
            return ZERO
        hi=sum((ends[1] if k>0 else ends[0])*k for ends,k in zip(box,n))-dot(n,p)
        if hi>0:
            full=False
    if full:
        return math.prod(b-a for a,b in box)
    return intersect(faces,box_planes(box))


def make_grid(grid,models,props,outputs):
    fields(grid,"origin_m size_m counts subdivisions source","网格")
    label(grid["source"],"网格依据")
    for k in ("origin_m","size_m","counts"):
        need(type(grid[k])==list and len(grid[k])==3,k+" 需要 E/N/Z 三项")
    origin=[num(i,"网格起点") for i in grid["origin_m"]]
    size=[num(i,"网格尺寸") for i in grid["size_m"]]
    counts=grid["counts"]
    depth=grid["subdivisions"]
    need(type(depth)==int and 0<=depth<=3 and min(size)>=MM*2**depth and
         all(type(i)==int and i>0 for i in counts) and math.prod(counts)<=20000,
         "网格需正整数格数、最多 2 万母格、0 至 3 层细分且最小边长不小于 1 mm")
    full_box=[(x,x+n*h) for x,h,n in zip(origin,size,counts)]
    segments=[s for m in models.values() for s in m["segments"]]
    for d,_,box,*_ in segments:
        need(all(a<=x and y<=b for (a,b),(x,y) in zip(full_box,box)),d+" 轮廓超出网格，禁止截短矿体")
    consumed=Counter()
    blocks=[BLOCK_HEADER]
    occupied,used=Counter(),Counter()
    status=Counter()
    budget=[0]
    total=ZERO
    def process(bid,box,level,pool):
        nonlocal total
        need(sum(status.values())<40000,"超过 4 万叶格，请分区复核")
        dims=tuple(b-a for a,b in box)
        volume=math.prod(dims)
        center=tuple((a+b)/2 for a,b in box)
        hits=Counter()
        relevant=[]
        exact_hits={}
        for seg in pool:
            v=overlap(box,seg,budget)
            if v:
                hits[seg[0]]+=v
                relevant.append(seg)
                exact_hits[seg[:2]]=v
        gap=volume-sum(hits.values())
        need(gap>=0,bid+" 分域交量超出格体积")
        mixed=len(hits)>1 or (gap>0 and bool(hits))
        if mixed and level<depth:
            # Reconcile children against this exact parent, per domain.
            children=Counter()
            for i,child in enumerate(itertools.product(*[((a,m),(m,b)) for (a,b),m in zip(box,center)])):
                children.update(process(bid+"."+str(i),child,level+1,relevant))
            need(children==hits,bid+" 子格之和与母格相交量不符")
            return hits
        total+=volume
        key=next(iter(hits),None)
        count=""
        if not hits:
            state="无域"
        elif mixed:
            state="跨界"
        elif props[key]["density"] is None:
            state="无属性"
        else:
            state="整格"
            item=props[key]
            count=len(blocks)
            blocks.append([count,bid,*map(exact,(*center,*dims)),item["material"],
                           exact(item["grade_pct"]),exact(item["density"]),item["category"]])
            used[key]+=volume
        consumed.update(exact_hits)
        status[state]+=1
        occupied.update(hits)
        for d,v in hits.items():
            outputs["parts"].append([bid,d,props[d]["source_row"],v,str(v),v/volume,state,count])
        outputs["grid"].append([bid,*center,*dims,level,volume,volume-gap,gap,str(gap),state,count])
        return hits
    for ix in itertools.product(*(range(n) for n in counts)):
        box=tuple((x+i*h,x+(i+1)*h) for x,i,h in zip(origin,ix,size))
        process("S"+"-".join(str(i+1) for i in ix),box,0,segments)
    need(total==math.prod(b-a for a,b in full_box),"母格与叶格总体积不符")
    for d,i,_,_,_,v in segments:
        need(consumed[d,i]==v,f"{d} 第{i+1}段网格与闭壳交量不符")
    ledger={}
    sums=Counter()
    for d,p in props.items():
        v=models[d]["vol"]
        need(occupied[d]==v,d+" 全域格量与闭壳不平")
        t=g=None
        if p["density"] is not None:
            t=p["density"]*v
            g=p["grade_pct"]*t/100
            sums[p["material"]+"_t"]+=t
            sums[p["material"]+"_component_t"]+=g
        outputs["balance"].append([d,p["material"],p["category"],v,occupied[d],used[d],v-used[d],
                                   p["density"],p["grade_pct"],t,g,p["source_row"]])
        ledger[d]=dict(shell_m3=v,grid_m3=occupied[d],whole_m3=used[d],held_m3=v-used[d],
                       tonnes=t,component_t=g,triangles=len(models[d]["mesh"]))
    complete=all(p["density"] is not None for p in props.values())
    totals=None
    if complete:
        totals=dict(ore_t=sums["ore_t"],waste_t=sums["waste_t"],
                    ore_grade_pct=sums["ore_component_t"]*100/sums["ore_t"] if sums["ore_t"] else None)
    return dict(grid_m3=total,unassigned_m3=total-sum(occupied.values()),counts=dict(status),
                domains=ledger,totals=totals),blocks


def plan_overlap(poly,border):
    """Sutherland-Hodgman in horizontal projection, CCW polygons."""
    for p,q in edges(border):
        if len(poly)<3:
            return []
        step=sub(q,p)
        out=[]
        for a,b in edges(poly):
            x,y=det(step,sub(a,p)),det(step,sub(b,p))
            if x>=0:
                out.append(a)
            if x*y<0:
                out.append(add(a,mul(x/(x-y),sub(b,a))))
        poly=out
    return poly if len(poly)>=3 and area(poly)>0 else []


def surface_z(boundary,p):
    n,o=boundary
    return o[2]-dot(n[:2],sub(p,o[:2]))/n[2]


def isoline(poly,scores):
    pts=set()
    for (a,b),(x,y) in zip(edges(poly),edges(scores)):
        if x==0:
            pts.add(a)
        if x*y<0:
            pts.add(add(a,mul(x/(x-y),sub(b,a))))
    return (min(pts),max(pts)) if len(pts)>=2 else None


def contours_map(out,levels,models,outputs):
    """Overlay roof and floor footprints. Integrate piecewise-linear thickness."""
    fields(levels,"roof_m floor_m thickness_m","等值线")
    schedule=[]
    for key,code,name in (("roof_m","R","顶板"),("floor_m","F","底板"),("thickness_m","H","铅直厚度")):
        raw=levels[key]
        need(type(raw)==list and len(raw)<=20,"每种等值线限 20 级")
        values=[num(v,name) for v in raw]
        need(values==sorted(set(values)) and (code!="H" or min(values,default=0)>=0),
             name+" 等值级需严格递增，厚度不应为负")
        for j,value in enumerate(values,1):
            schedule.append((code+f"{j:02}",name,value))
    body=[]
    layers={"0":7}
    linepoints=[]
    for index,(d,m) in enumerate(models.items(),1):
        seen=set()
        for _,i,_,faces,planes,v in m["segments"]:
            roofs=[(f,n) for f,n in zip(faces,planes) if n[0][2]>0]
            floors=[(f,n) for f,n in zip(faces,planes) if n[0][2]<0]
            total=ZERO
            piece=0
            for (roof,top),(floor,bottom) in itertools.product(roofs,floors):
                poly=plan_overlap([p[:2] for p in roof],[p[:2] for p in reversed(floor)])
                if not poly:
                    continue
                piece+=1
                z={p:surface_z(top,p) for p in poly}
                base={p:surface_z(bottom,p) for p in poly}
                h={p:z[p]-base[p] for p in poly}
                need(min(h.values())>=0,d+" 顶底板倒置")
                for tri in fan(poly):
                    total+=area(tri)*sum(h[p] for p in tri)/3
                for j,p in enumerate(poly,1):
                    outputs["footprints"].append([d,i+1,piece,j,*p,z[p],base[p],h[p]])
                for code,name,value in schedule:
                    vals={"R":z,"F":base,"H":h}[code[0]]
                    layer=f"D{index:02}_{code}"
                    scores=[vals[p]-value for p in poly]
                    row=[d,i+1,piece,name,value]
                    if not any(scores):
                        outputs["levels"].append(row+["整片同值，查顶底分片"]+[""]*6)
                        continue
                    pair=isoline(poly,scores)
                    if pair is None or (layer,pair) in seen:
                        continue
                    seen.add((layer,pair))
                    a,b=pair
                    height=ZERO if code[0]=="H" else value
                    outputs["levels"].append(row+["线段",layer,*a,*b,height])
                    layers[layer]={"R":1,"F":5,"H":3}[code[0]]
                    body.extend([0,"LINE",8,layer])
                    for j,p in enumerate(pair):
                        point=(*p,height)
                        linepoints.append(point)
                        for k,vv in zip((10+j,20+j,30+j),point):
                            body.extend([k,format(float(vv),".17g")])
                    need(len(linepoints)<=100000,"等值线过多，缩小范围或减少等级")
            need(total==v,d+" 铅直厚度积分与站间壳体积不符")
            outputs["projected"].append([d,i+1,piece,total,v,total-v])
    if linepoints:
        emit_dxf(out/"顶底等高与等厚.dxf",linepoints,layers,body)



OUT = {
    "footprints":("顶底分片","域号 站间段 分片 点序 E N 顶板m 底板m 铅直厚度m"),
    "levels":("等值线核对","域号 站间段 分片 类型 等值m 状态 图层 起E 起N 终E 终N 图上Z"),
    "projected":("铅直厚度积分","域号 站间段 分片数 积分m³ 闭壳m³ 差m³"),
    "cuts":("剖面复切","域号 线号或中切 站距m 点序 里程m 标高m E N Z 复切面积m²"),
    "thickness":("顶底与厚度","域号 线号或中切 站距m 里程m E N 底板m 顶板m 铅直厚度m"),
    "dip":("视倾角","域号 线号或中切 边序 界面 起里程m 起高m 终里程m 终高m 顺线下降为正°"),
    "volumes":("断面与体积","域号 首线 末线 间距m 首面积m² 中切面积m² 末面积m² 平均端面法m³ 棱柱公式m³ 闭壳m³ 平均端面减壳m³ 闭壳精确m³"),
    "checks":("站间检查点","域号 点号 界面 E N 实测Z 站距m 里程m 复切Z 复切减实测m 依据"),
    "grid":("逐格去向","块号 E N Z dE dN dZ 层级 格体积m³ 已分域m³ 未覆盖m³ 未覆盖精确m³ 状态 候选行号"),
    "parts":("逐格分域","块号 域号 属性表行 相交m³ 精确m³ 格内体积分数 状态 候选行号"),
    "balance":("域量平衡","域号 物料 类别 闭壳m³ 分格合计m³ 有属性整格m³ 暂扣m³ 密度t/m³ 品位% 整域原地t 整域组分t 属性表行"),
}


def write_exchange(out,frame,props,models):
    """R12 polyface shell, with original polylines and intermediate recuts on separate layers."""
    body=[]
    layers={"0":7}
    faces=["实体层 面号 顶点1 顶点2 顶点3".split()]
    coords=["实体层 域号 点号 E N Z".split()]
    def emit(*args):
        body.extend(map(str,args))
    def vertex(layer,p,flag):
        xyz=[format(float(i),".17g") for i in p]
        emit(0,"VERTEX",8,layer,70,flag,10,xyz[0],20,xyz[1],30,xyz[2])
    for index,(d,m) in enumerate(models.items(),1):
        layer=f"D{index:02d}"
        color=30 if props[d]["material"]=="ore" else 8
        layers[layer]=color
        vertices={p:i for i,p in enumerate(dict.fromkeys(itertools.chain.from_iterable(m["mesh"])),1)}
        emit(0,"POLYLINE",8,layer,66,1,70,64,71,len(vertices),72,len(m["mesh"]),10,0,20,0,30,0)
        for point,j in vertices.items():
            coords.append([layer,d,j,*(format(float(q),".17g") for q in point)])
            vertex(layer,point,192)
        for j,tri in enumerate(m["mesh"],1):
            a,b,c=[vertices[p] for p in tri]
            faces.append([layer,j,a,b,c])
            emit(0,"VERTEX",8,layer,70,128,10,0,20,0,30,0,71,a,72,b,73,c)
        emit(0,"SEQEND",8,layer)
        for j,(s,poly) in enumerate(sorted(m["cuts"].items()),1):
            line=layer+("_MID" if j%2==0 else "_SEC")
            layers[line]=4 if j%2==0 else 3
            pts=m["world"][j//2] if j%2 else [frame.world(s,p) for p in poly]
            emit(0,"POLYLINE",8,line,66,1,70,9,10,0,20,0,30,0)
            for p in pts:
                vertex(line,p,32)
            emit(0,"SEQEND",8,line)
    emit_dxf(out/"剖面与分域.dxf",[r[3:] for r in coords[1:]],layers,body)
    table(out/"网格顶点.csv",coords)
    table(out/"有向面.csv",faces)


def emit_dxf(path,points,layers,body):
    header=[0,"SECTION",2,"HEADER",9,"$ACADVER",1,"AC1009"]
    for label,fun in (("$EXTMIN",min),("$EXTMAX",max)):
        header.extend([9,label])
        for j in range(3):
            header.extend([10+10*j,format(fun(float(row[j]) for row in points),".17g")])
    header.extend([0,"ENDSEC",0,"SECTION",2,"TABLES",0,"TABLE",2,"LTYPE",70,1,
                   0,"LTYPE",2,"CONTINUOUS",70,0,3,"Solid line",72,65,73,0,40,0,
                   0,"ENDTAB",0,"TABLE",2,"LAYER",70,len(layers)])
    for layer,col in layers.items():
        header.extend([0,"LAYER",2,layer,70,0,62,col,6,"CONTINUOUS"])
    header.extend([0,"ENDTAB",0,"ENDSEC",0,"SECTION",2,"BLOCKS",0,"ENDSEC",0,"SECTION",2,"ENTITIES"])
    content=("\r\n".join(map(str,header+body+[0,"ENDSEC",0,"EOF"]))+"\r\n").encode("ascii")
    need(len(content)<=16*1024**2,"DXF 超出回读上限，请分区")
    path.write_bytes(content)


def write_preview(out,frame,props,models,info,issues):
    root=out/"sections"
    root.mkdir()
    ceiling=max(p[2] for m in models.values() for t in m["mesh"] for p in t)
    floor=min(p[2] for m in models.values() for t in m["mesh"] for p in t)
    scale=min(740/float(frame.length),310/float(ceiling-floor))
    def xy(u,z):
        return (460+scale*float(u-frame.length/2),246-scale*float(z-(ceiling+floor)/2))
    def point(p):
        x,y=xy(*p)
        return f"{x:.4f},{y:.4f}"
    def text(x,y,txt,sz=15,anchor="start",color="#243b4a"):
        return (f'<text x="{x}" y="{y}" font-size="{sz}" text-anchor="{anchor}" '
                f'fill="{color}">{escape(str(txt))}</text>')
    pages=[]
    for j,s in enumerate(sorted(next(iter(models.values()))["cuts"])):
        source=j%2==0
        title=("原线 "+frame.lines[j//2]+" 与实体复切" if source else "站间中切 "+str((j+1)//2))
        svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 510" font-family="sans-serif">',
             '<rect width="920" height="510" fill="#fff"/>',
             text(24,31,title,21),text(895,31,f"站距 {display(s)} m · 标高与里程等比例",15,"end"),
             text(24,61,"橙色为矿石，灰色为废石。蓝色虚线为实体复切。原线图中的深色实线为输入圈线。",14)]
        for k in range(5):
            u=frame.length*k/4
            z=floor+(ceiling-floor)*k/4
            x,y=xy(u,z)
            svg.extend([f'<path d="M {x},82 V 410 M 90,{y} H 830" fill="none" stroke="#edf0f2"/>',
                        text(x,438,display(u),13,"middle"),text(83,y+5,display(z),13,"end")])
        for d,m in models.items():
            ring=m["cuts"][s]
            coords=" ".join(point(p) for p in ring)
            color="#f1aa50" if props[d]["material"]=="ore" else "#cad6d8"
            svg.append(f'<polygon points="{coords}" fill="{color}" opacity=".85"/>')
            if source:
                old=" ".join(point(frame.local(p)[1:]) for p in m["world"][j//2])
                svg.append(f'<polygon points="{old}" stroke="#172f40" fill="none" stroke-width="3"/>')
            svg.append(f'<polygon points="{coords}" stroke="#008dc5" fill="none" stroke-dasharray="6 4" stroke-width="2"/>')
            x,y=xy(*(sum(col)/len(ring) for col in zip(*ring)))
            svg.append(text(x,y+4,d,14,"middle"))
        svg.extend([text(460,473,"A → B 沿线实距 (m)　　纵轴为真实标高 (m)　　仅供模型复核",15,"middle"),"</svg>"])
        name=f"{j+1:03d}.svg"
        (root/name).write_bytes("\n".join(svg).encode("utf-8"))
        pages.append(f'<a href="sections/{name}"><img src="sections/{name}" alt="{escape(title)}"></a>')
    state="暂缓送设计" if issues else "满足本工具的方案块表输出条件"
    html=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>剖面复核</title>',
          '<style>body{margin:2em auto;max-width:1000px;font:16px/1.7 sans-serif;color:#183545;background:#f3f6f7;padding:0 16px}img{width:100%;margin:10px auto}a{color:#126077}</style>',
          f'<h1>{escape(info["name"])} · {state}</h1>',
          f'<p>{escape(info["crs"])} ｜ {escape(info["z_datum"])} ｜ {escape(info["model_date"])}</p>',
          '<p>原线实切检查重建是否一致。中切是模型推算。请另查站间检查点及原始图件。剖面两端不外推，白色区域无域。</p>',
          *[f"<p>{escape(v)}</p>" for v in issues],
          '<p>点开单图可放大核对。小域可能遮挡标签，请以表中点序和域号为准。</p>',
          " · ".join(f'<a href="{escape(p.name)}">{escape(p.stem)}</a>' for p in sorted(out.glob("*.csv"))),
          *pages,"</html>"]
    (out/"index.html").write_bytes("\n".join(html).encode("utf-8"))


def generate(cfg,out):
    c,t,paths=sources(cfg)
    info,expected=metadata(c,t["report"])
    props=attributes(t["domains"])
    frame=Frame(c,t["stations"])
    rings,register=contours(t["contours"],frame,props)
    need(sum(map(len,rings.values()))<=5000,"超过 5000 个原线点，请分区")
    outputs={k:[header.split()] for k,(_,header) in OUT.items()}
    models={d:loft(d,frame,rings,outputs) for d in props}
    checked=compare(frame,props,models,t["checks"],outputs)
    ledger,blocks=make_grid(c["grid"],models,props,outputs)
    issues=[]
    missing=sorted(set(props)-checked)
    if missing:
        issues.append("缺少独立站间检查点的域 "+"、".join(missing))
    if ledger["unassigned_m3"]:
        issues.append("模型网格有未覆盖体积，禁止默认填为废石")
    if ledger["counts"].get("跨界"):
        issues.append("末级格仍跨界，禁止按比例摊到整格")
    if ledger["totals"] is None:
        issues.append("部分域未赋值，不能计算完整吨位和品位")
    elif not ledger["totals"]["ore_t"]:
        issues.append("无原矿量")
    else:
        for title,(_,key) in TOTALS.items():
            if key not in expected:
                issues.append("原表缺 "+title)
            elif ledger["totals"][key]!=expected[key]:
                issues.append(title+" 与原表并非精确相等，请查单位、范围和舍入依据")
    need(len(blocks)<=40001,"整格数过多")
    out.mkdir()
    contours_map(out,c["levels"],models,outputs)
    table(out/"圈线坐标.csv",register)
    for k,(stem,_) in OUT.items():
        table(out/(stem+".csv"),outputs[k])
    if not issues:
        need(ledger["counts"]=={"整格":len(blocks)-1},"块表完整性检查失败")
        table(out/"矿岩块段.csv",blocks)
    write_exchange(out,frame,props,models)
    write_preview(out,frame,props,models,info,issues)
    record=dict(schema=SCHEMA,status="review" if issues else "ready",issues=issues,
                project=info,source={p.name:h for p,h in paths.items()},inputs=c,
                properties=props,original=expected,ledger=ledger,exported=0 if issues else len(blocks)-1,
                note="分数表示输入小数下的几何计算值。源资料和地质解释仍需复核。")
    dump(out/"model.json",record)
    for p,h in paths.items():
        need(digest(read(p))==h,p.name+" 在建模期间发生变化")
    return record,blocks


def linked(folder,record,blocks,model):
    need(record["status"]=="ready","当前剖面结果不满足方案交接条件")
    audit=load(read(folder/"audit.json"))
    design=load(read(folder/"design.json",64*1024**2))
    mapping=load(read(folder/"mapping.json",64*1024**2))
    need(audit["status"]=="study","请先单独运行 design.py build、verify，核对方案状态")
    for name,val in record["project"].items():
        basis=design if name in ("name","crs","z_datum") else design["basis"]
        need(basis.get(name)==val,"方案与模型元数据不符 "+name)
    for key,n in record["original"].items():
        need(F(design["basis"]["model_"+key.replace("ore_grade_pct","grade_pct")])==n,
             "方案采用总量不同 "+key)
    entry=record["inputs"]["files"]["report"]
    for key,h in ((entry["name"],entry["sha256"]),("矿岩块段.csv",digest(read(model/"矿岩块段.csv")))):
        need(any(r["name"]==key and r["role"]=="geo" and r["sha256"]==h for r in mapping["sources"]),
             "方案映射缺相同版本的地质资料 "+key)
    need(len(design["blocks"])==len(blocks)-1,"方案原块数量有异")
    for r,b in zip(blocks[1:],design["blocks"]):
        for k,v in zip(BLOCK_KEYS,r[1:]):
            actual=b[k]
            need((actual==v if k in ("id","material","category") else F(actual)==F(v)),
                 "方案原块不符 "+r[1]+" "+k)


def inventory(folder):
    files={}
    for p in folder.rglob("*"):
        need(not p.is_symlink() and not getattr(p,"is_junction",lambda:False)(),"结果含重定向路径")
        files[p.relative_to(folder).as_posix()]=None if p.is_dir() else digest(read(p,64*1024**2))
    return files


def build(config,out):
    cfg,out=Path(config),Path(out)
    need(not out.exists() and not out.is_symlink(),"请指定新的输出目录")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".section-") as tmp:
        root=Path(tmp)/"result"
        record,_=generate(cfg,root)
        need(not out.exists() and not out.is_symlink(),"输出目录已被占用")
        root.rename(out)
    return record


def verify(config,out,design=None):
    cfg,out=Path(config),Path(out)
    need(out.is_dir() and not out.is_symlink(),"未找到原建模结果")
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".section-check-") as tmp:
        root=Path(tmp)/"result"
        record,blocks=generate(cfg,root)
        old,new=inventory(out),inventory(root)
        diff=[p for p in sorted(old.keys()|new.keys()) if p not in old or p not in new or old[p]!=new[p]]
        need(not diff,"重建不符，检查版次、缺失或修改项 "+"、".join(diff[:6]))
        if design is not None:
            linked(Path(design),record,blocks,out)
    return record


def main():
    p=argparse.ArgumentParser(description="已核平行剖面 → 闭壳与复切 → 分域交量 → 方案原块核对")
    sub=p.add_subparsers(dest="action",required=True)
    for cmd in ("build","verify"):
        parser=sub.add_parser(cmd)
        parser.add_argument("config",type=Path)
        parser.add_argument("--out",type=Path,required=True)
        if cmd=="verify":
            parser.add_argument("--design",type=Path,help="已用 design.py verify 复算的方案目录")
    opt=p.parse_args()
    try:
        result=(build(opt.config,opt.out) if opt.action=="build"
                else verify(opt.config,opt.out,opt.design))
        print(json.dumps(dict(status=result["status"],exported=result["exported"],
                              issues=result["issues"],linked=bool(getattr(opt,"design",None))),
                         ensure_ascii=False))
        return 0
    except (ValueError,TypeError,KeyError,IndexError,ArithmeticError,OSError,csv.Error,RecursionError) as e:
        print("剖面复核中止 "+str(e),file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())

