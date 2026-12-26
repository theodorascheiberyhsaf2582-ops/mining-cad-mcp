"""Center lines with tangent circular fillets, local chainage and explicitly synthetic terrain."""
from __future__ import annotations
import math
import csv
import bisect
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from network import at, dump

# Width excluding shoulders, fillet radius, beginning/end road center elevation,
# flat lengths at each end, local EN waypoints. The origin is arbitrary.
ALIGNMENTS = [
    ("R01","西侧进矿公路",11.,62,967,1000.35,10,94,
     [(-820,-545),(-686,-545),(-568,-422),(-540,-301),(-460,-234),(-340,-234)]),
    ("R02","东侧风井联络路",8.,52,1000.35,1070.35,74,102,
     [(267,-234),(402,-234),(640,-123),(702,-22),(677,114),(585,193),
      (381,181),(319,235),(319,350),(410,350)]),
    ("R03","广场运输干道",12.,24,1000.35,1000.35,0,0,
     [(-340,-234),(267,-234)]),
    ("R04","南环场道路",9.,32,1000.35,1000.35,0,0,
     [(-340,-234),(-340,-401),(267,-401),(267,-234)]),
    ("R05","北环场道路",9.,26,1000.35,1000.35,0,0,
     [(-340,-109),(267,-109),(267,-234)]),
    ("R06","斜坡道接线",10.,22,1000.35,1000,0,0,[(-340,-234),(-340,-80)]),
    ("R07","生产区纵路",9.,20,1000.35,1000.35,0,0,[(14,-401),(14,-109)]),
    ("R08","生活区支路",7.,20,1000.35,1000.35,0,0,[(-135,-401),(-135,-234)]),
    ("R09","精矿外运公路",10.,64,1000.35,963,43,18,
     [(170,-401),(170,-496),(309,-552),(462,-512),(628,-551),(753,-499),(820,-499)]),
    ("R10","风机房支路",6.,18,1070.35,1070.35,0,0,
     [(410,350),(410,312),(499,312)]),
    ("R11","回水池检修路",6.,36,1000.35,1013.35,15,45,
     [(82,-109),(82,-24),(21,48),(21,111),(89,111)]),
]
# Intentionally snap the north-west service junction to the portal approach in 3D.
# The short last part descends to the portal floor.
EXTRA = {"R03":[-135.,14.],"R04":[-135.,14.,170.],"R05":[14.,82.],"R06":[-109.],"R07":[-234.]}
PADS = [(-398,305,-436,-82,1000), (367,531,285,414,1070), (62,239,46,152,1013)]


def ease(t):
    t = min(1,max(0,t))
    return t*t*(3-2*t)


def grade(x,y):
    """Imaginary hillside, with three bench pads. No relation to a real survey."""
    v=1008+.074*y+.009*x+5.5*math.sin((x+y)/181)+5*math.cos((x-y)/149)
    for x0,y0,dx,dy,h in [(-519,425,310,212,125),(-135,574,275,141,79),
                           (214,542,310,184,84),(716,473,199,195,93),(-680,128,133,238,36),
                           (-460,0,180,170,36),(402,0,200,157,24)]:
        v+=h*math.exp(-(((x-x0)/dx)**2+((y-y0)/dy)**2))
    v+=(math.sin(x/39.7+.45*math.cos(y/47))+math.cos(y/24+math.sin(x/36))*.44)*1.8
    for a,b,c,d,height in PADS:
        distance=math.hypot(max(0,a-x,x-b),max(0,c-y,y-d))
        v=height+(v-height)*ease(distance/59)
    return v


def xy(part,s):
    a,b,x,y,az,curv=part
    length=min(max(0,s-a),b-a)
    h=curv*length/2
    chord=2*math.sin(h)/curv if curv else length
    return x+chord*math.sin(az+h),y+chord*math.cos(az+h),az+2*h


def plan(pi,r):
    parts=[]
    def seg(pt,az,dist,k=0):
        start=parts[-1][1] if parts else 0.
        if dist>1e-7:
            parts.append((start,start+dist,*pt,az,k))
    pt=pi[0]
    angle=lambda u,v:math.atan2(v[0]-u[0],v[1]-u[1])
    for a,b,c in zip(pi,pi[1:],pi[2:]):
        before=angle(a,b)
        delta=math.remainder(angle(b,c)-before,math.tau)
        assert 1e-5<abs(delta)<math.pi-.01
        tangent=r*math.tan(abs(delta)/2)
        start=(b[0]-math.sin(before)*tangent,b[1]-math.cos(before)*tangent)
        assert (start[0]-pt[0])*math.sin(before)+(start[1]-pt[1])*math.cos(before)>0
        seg(pt,before,math.dist(pt,start))
        seg(start,before,r*abs(delta),math.copysign(1/r,delta))
        pt=xy(parts[-1],parts[-1][1])[:2]
    seg(pt,angle(*pi[-2:]),math.dist(pt,pi[-1]))
    assert math.dist(xy(parts[-1],parts[-1][1])[:2],pi[-1])<1e-6
    return parts


def stations(key,parts):
    ss={0.}
    for a,b,x,y,az,curve in parts:
        count=math.ceil((b-a)/(3.8 if curve else 8))
        for j in range(1,count+1):
            ss.add(a+(b-a)*j/count)
        if not curve:
            for v in EXTRA.get(key,[]):
                if key in ('R06','R07'):
                    d=(v-y)/math.cos(az)
                else:
                    if abs(math.sin(az))<1.e-5: continue
                    d=(v-x)/math.sin(az)
                if 0<d<b-a:
                    ss.add(a+d)
    return sorted(set(round(s,8) for s in ss))


def heights(L,z0,z1,flat0,flat1,key):
    # Parabolic transitions at the two ends of a constant grade ramp.
    if key=="R06":
        return [(0,z0,0),(125,z0,0),(154,z1,0)]
    if z0==z1:
        return [(0,z0,0),(L,z1,0)]
    half=min((L-flat0-flat1)*.12,24,flat0*.8,flat1*.8)
    a=flat0+half
    b=L-flat1-half
    v=(z1-z0)/(b-a)
    R=2*half/abs(v)
    return [(0,z0,0),(a,z0,R),(b,z1,R),(L,z1,0)]


def elevation(v,s):
    i=max(0,min(len(v)-2,bisect.bisect_right([p[0] for p in v],s)-1))
    slopes=[(b[1]-a[1])/(b[0]-a[0]) for a,b in zip(v,v[1:])]
    base=v[i][1]+(s-v[i][0])*slopes[i]
    for j,(d,h,r) in enumerate(v):
        if r:
            delta=slopes[j]-slopes[j-1]
            radius=r*abs(delta)*.5
            if abs(s-d)<radius:
                base+=math.copysign((radius-abs(s-d))**2/(2*r),delta)
    return base


def alignment(data):
    key,title,width,r,z0,z1,flat0,flat1,pi=data
    parts=plan(pi,r)
    L=parts[-1][1]
    v=heights(L,z0,z1,flat0,flat1,key)
    samples=stations(key,parts)
    samples=sorted(set(samples+[round(q[0],8) for q in v]))
    # Prefer exact intersections and plan/vertical break points over adjacent samples.
    must=[q[0] for q in parts]+[L]+[q[0] for q in v]
    points=[]
    for s in samples:
        if points and s-points[-1][0]<.06:
            if min(abs(s-x) for x in must)<1e-6: points.pop()
            else: continue
        j=max(0,bisect.bisect_right([q[0] for q in parts],s)-1)
        x,y,a=xy(parts[j],s)
        z=elevation(v,s)
        points.append([s,x,y,z,a])
    assert abs(points[-1][0]-L)<1e-5
    snap=[at(t,8) for t in points]
    g=max(abs((b[3]-a[3])/(b[0]-a[0])) for a,b in zip(snap,snap[1:]))
    return dict(code=key,name=title,width=width,shoulder=1.0,parts=parts,points=snap,vertical=v,
                length=L,max_grade=g,radius=r if len(pi)>2 else None,pi=pi,
                spatial=sum(math.dist(a[1:4],b[1:4]) for a,b in zip(snap,snap[1:])))


def station_point(row,offset):
    s,x,y,z,a=row
    return x+offset*math.cos(a),y-offset*math.sin(a),z


def link_check(roads):
    """Split each centerline wherever a second road attaches and test access."""
    pairs={}
    for road in roads:
        for j,(s,x,y,z,az) in enumerate(road["points"]):
            pairs.setdefault((round(x,4),round(y,4)),[]).append([road["code"],j,s,z])
    joins=[]
    graph={r["code"]:set() for r in roads}
    for loc,detail in pairs.items():
        if len(detail)<2:continue
        assert max(row[3] for row in detail)-min(row[3] for row in detail)<.002,(loc,detail)
        ids=set(row[0] for row in detail)
        for i in ids:graph[i].update(ids-{i})
        joins.append(dict(at=loc,links=detail))
    visited={"R01"}
    for _ in roads:visited.update(set().union(*(graph[k] for k in visited)))
    assert len(visited)==len(roads),graph
    return dict(links=joins, connected=True, total_m=sum(r["length"] for r in roads),
                count=len(roads), samples=sum(len(r["points"]) for r in roads),
                arcs=sum(bool(p[-1]) for r in roads for p in r["parts"]))


def generate():
    r=[alignment(d) for d in ALIGNMENTS]
    checks=link_check(r)
    return r,checks


class Terrain:
    """Procedural relief. All height samples come from this single imaginary surface."""
    def __init__(self, roads):
        self.grid={}
        for road in roads:
            if road["code"] not in ("R01","R02","R09","R11"):continue
            for a,b in zip(road["points"],road["points"][1:]):
                dx=b[1]-a[1]
                dy=b[2]-a[2]
                obj=(a,dx,dy,b[3]-a[3],1/(dx*dx+dy*dy),road["width"]*.5)
                for x in range(math.floor((a[1]-72)/48),math.floor((a[1]+72)/48)+1):
                    for y in range(math.floor((a[2]-72)/48),math.floor((a[2]+72)/48)+1):
                        self.grid.setdefault((x,y),[]).append(obj)

    def near(self,x,y):
        best=(64.,0,0,0)
        for a,dx,dy,dz,inv,hw in self.grid.get((math.floor(x/48),math.floor(y/48)),()):
            u,v=x-a[1],y-a[2]
            t=max(0.,min(1.,(dx*u+dy*v)*inv))
            d=math.hypot(u-dx*t,v-dy*t)
            if d<best[0]:
                best=(d,a[3]+dz*t,hw,a[0]+t/math.sqrt(inv))
        return best

    def get(self,x,y,cut=False):
        z=grade(x,y)
        d,h,w,s=self.near(x,y)
        if d<64:
            pad=min(math.hypot(max(0,a-x,x-b),max(0,c-y,y-e)) for a,b,c,e,_ in PADS)
            bench=h-.35+2.4*math.sin(s/63.)+.017*(d-w)
            z+=ease((64-d)/48)*ease(pad/32)*(bench-z)
            if cut:
                # A recess under the open road bands keeps relief out of the pavement.
                z-=max(0,z-h+1.15)*ease((w+12-d)/7.)
        if -84<y<-41 and abs(x+340)<13:
            z+=ease((13-abs(x+340))/6)*ease((y+84)/5)*(1000+ease((y+74)/33)*10-z)
        return z


def line(*values):
    return " ".join(str(t) if isinstance(t,int) else f"{t:.11f}" for t in values)


def half(road,row,side,terrain):
    w=road["width"]/2
    s,x,y,z,a=row
    shoulder=w+1
    outer=shoulder+(7 if road["code"] in ("R01","R02","R09","R11") else 1.5)
    p,q,_=station_point(row,outer*side)
    return [(0.,z),(side*w,z-.017*w),(side*shoulder,z-.017*w-.035),(side*outer,terrain.get(p,q))]


def engineering(road,terrain,directory):
    """Supported PM/3DR subset for file-level interchange. Not a vendor-issued project."""
    folder=directory/road["code"]
    folder.mkdir(exist_ok=True,parents=True)
    parts=road["parts"]
    key=road["code"]
    pm=["HINTCAD6.00_PM_SHUJU_PM",f"{len(parts)} NULL NULL 0",
        line(0,0,0,0,parts[0][3],parts[0][2])]
    for part in parts:
        s,t,x,y,a,k=part
        xx,yy,b=xy(part,t)
        r=abs(1/k) if k else 0
        cx,cy=(x+math.cos(a)/k,y-math.sin(a)/k) if k else (0,0)
        pm.extend([line(1 if k>=0 else -1,0,t-s,0,r,r,3 if k else 1),
                   line(y,x,0,0,yy,xx,cy,cx),line(s,t,a,b)])
    zdm=["HINTCAD5.83_ZDM_SHUJU",str(len(road["vertical"]))]
    for s,z,r in road["vertical"]:zdm.append(line(s,z,r,0,0))
    sta=["HINTCAD5.84_STA_SHUJU"]
    design=["HINTCAD5.83_HDM_SHUJU"]
    dmx=["HINTCAD5.83_DMX_SHUJU"]
    ground=["HINTCAD5.83_HDM_SHUJU"]
    rows=[]
    for seq,row in enumerate(road["points"],1):
        s,x,y,z,a=row
        z0=terrain.get(x,y)
        sta.append(line(s,1))
        dmx.append(line(s,z0))
        ground.append(line(s))
        design.append(line(s))
        for side in (-1,1):
            ps=half(road,row,side,terrain)
            rows.append([key,seq,round(s,5),"左" if side<0 else "右",*at((x,y,z,z0)),*at(ps[-1])])
            design.append(line(len(ps)+1,0,z,*(v for pair in ps for v in pair)))
            width=abs(ps[-1][0])
            dxs=sorted(set([2.,4.,width-1,width,width+3,width+10,width+20]))
            inc=[]
            last,h=0.,z0
            for offset in dxs:
                xx,yy,_=station_point(row,side*offset)
                height=terrain.get(xx,yy)
                inc.extend([offset-last,height-h])
                last,h=offset,height
            ground.append(line(len(dxs),*inc))
    items=dict(pm=pm,zdm=zdm,sta=sta,dmx=dmx,hdm=ground)
    items["3dr"]=design
    for ext,lines in items.items():
        file=folder/(key+"."+ext)
        buf=("\r\n".join(lines)+"\r\n").encode("ascii")
        if file.exists():
            assert file.read_bytes()==buf, "选择全新目录，现有道路源文件不同。"
        else:
            file.write_bytes(buf)
    return folder/(key+".pm"),rows


def build(out):
    import sync_roads, desk_api
    import hashlib
    roads,report=generate()
    terrain=Terrain(roads)
    directory=out/"道路源表"
    work=out/"工作区"
    work.mkdir(parents=True,exist_ok=True)
    allrows=[]
    report["roads"]=[]
    for road in roads:
        source,rows=engineering(road,terrain,directory)
        allrows.extend(rows)
        name=road["code"]+"-"+road["name"]
        if not (work/sync_roads.ROOT/name).exists():
            resp=sync_roads.build(work,name,source)
            pin=resp["sha256"]
        else:
            pin=sync_roads.metadata(work,name)[2]
        checked=sync_roads.verify(work,name,pin)
        folder,doc,_=sync_roads.metadata(work,name)
        assert doc["input_sha256"]=={t.suffix[1:]:hashlib.sha256(t.read_bytes()).hexdigest()
                                    for t in source.parent.glob(road["code"]+".*")}
        assert checked["ground_checked"] and checked["open_ends"]==0 and not doc["beyond_ground"]
        assert checked["station_count"]==len(road["points"]) and abs(doc["plan_m"]-road["length"])<1.e-5
        assert doc["sta_verified"] and doc["zdm_max_m"]<.00001
        report["roads"].append(dict(code=road["code"],name=name,sha256=pin,length=doc["plan_m"],
                                    max_grade=road["max_grade"],stations=doc["station_count"],
                                    triangles=doc["triangles"],closed_ends=doc["closed_ends"],
                                    slope_end_gap_m=doc["closed_max_m"],profile_error_m=doc["zdm_max_m"]))
        print("checked",name,doc["station_count"],doc["closed_ends"],flush=True)
        if road["code"]=="R02":
            (directory/"风井联络路预览.html").write_text(desk_api.offline_road(work,name,pin),"utf8")
    with (directory/"逐桩设计与地面.csv").open("w",encoding="utf-8-sig",newline="") as f:
        csv.writer(f).writerows([["线路","序号","相对桩距m","半幅","东m","北m","路中高m","虚拟地面高m","端点偏距m","端点高程m"],*allrows])
    dump(directory/"道路核查.json",report)
    return report


if __name__=="__main__":
    import sys
    src=Path(__file__).resolve().parent
    sys.path.insert(0,str(src))
    from assemble import connect
    connect(Path(sys.argv[2]).resolve() if len(sys.argv)>2 else src.parents[1]/"skills")
    build(Path(sys.argv[1]).resolve())
