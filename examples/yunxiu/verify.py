"""Independent, read-only checks on the synthetic Yunxiu deliverables. No GUI."""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
import math
import re
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent
if __name__=="__main__":sys.path.insert(0,str(ROOT))


def need(ok,detail):
    if not ok:
        raise ValueError(detail)


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def rel(root,key):
    p=(root/key).resolve()
    need(p.is_relative_to(root.resolve()) and p.is_file(),key)
    return p


def glb(file):
    raw=file.read_bytes()
    magic,version,total,length,kind=struct.unpack_from("<4sIII4s",raw)
    need((magic,version,total,kind)==(b"glTF",2,len(raw),b"JSON"),file)
    a=20+length
    g=json.loads(raw[20:a])
    n,tag=struct.unpack_from("<I4s",raw,a)
    buf=memoryview(raw)[a+8:]
    need(tag==b"BIN\0" and n==len(buf) and 0<=n-g["buffers"][0]["byteLength"]<=3,file)
    need(g.get("extras")==dict(axes="east,up,-north",origin_ENZ_m=[0,0,800],unit="m",teaching=True),file)
    def data(ai,kind,number,fmt):
        spec=g["accessors"][ai]
        view=g["bufferViews"][spec["bufferView"]]
        i=view["byteOffset"]
        length=view["byteLength"]
        need(spec["type"]==kind and spec["componentType"]==number
             and not spec.get("byteOffset") and not view.get("byteStride")
             and i%4==0 and 0<=i<i+length<=n and length==struct.calcsize(fmt)*spec["count"],(file,ai))
        return buf[i:i+length]
    nodes=g["nodes"]
    need(sorted(g["scenes"][g.get("scene",0)]["nodes"])==list(range(len(nodes))),file)
    result={};points=faces=0
    for node in nodes:
        m=node["extras"]
        key=m["id"]
        need(key not in result and set(node)=={"mesh","name","extras"},key)
        prim,=g["meshes"][node["mesh"]]["primitives"]
        px=prim["attributes"]["POSITION"];cx=prim["attributes"]["COLOR_0"]
        xyz=data(px,"VEC3",5126,"<3f")
        col=data(cx,"VEC4",5123,"<4H")
        idx=data(prim["indices"],"SCALAR",5125,"<I")
        npts=len(xyz)//12
        need(npts>0 and len(col)==8*npts and len(idx)==m["faces"]*12 and prim["mode"]==4,key)
        for e,up,neg_n in struct.iter_unpack("<3f",xyz):
            for z,lo,hi in zip((e,-neg_n,up+800),*m["bounds"],strict=True):
                need(lo-.0001<=z<=hi+.0001,(key,"ENZ",z,lo,hi))
        for i,j,k in struct.iter_unpack("<3I",idx):
            need(max(i,j,k)<npts and len({i,j,k})==3,(key,"index",i,j,k))
        digest=hashlib.sha256()
        for part in (xyz,col,idx):digest.update(part)
        result[key]=(m,digest.hexdigest())
        points+=npts
        faces+=m["faces"]
    return result,dict(objects=len(result),vertices=points,triangles=faces,sha256=sha(file))


def verify_models(folder,meta):
    full,info=glb(folder/"云岫铜矿.glb")
    need(all(meta["layout"][k]==info[k] for k in ("objects","vertices","triangles")),info)
    items={k:v[0] for k,v in full.items()}
    need(len(full)==406 and Counter(x["group"] for x in items.values())==meta["layout"]["categories"],"object groups")
    outputs={"云岫铜矿":info}
    groups={"井下":lambda m:m["medium"]=="ug" and m["group"]!="body",
            "地表":lambda m:m["medium"]=="surface",
            "道路":lambda m:m["group"]=="road",
            "地质采场":lambda m:m["group"] in {"body","stope","raise","shaft","access"}}
    seen=set()
    for title,subset in groups.items():
        part,outputs[title]=glb(folder/(title+".glb"))
        need({k:d for k,d in full.items() if subset(d[0])}==part,title)
        seen.update(part)
    need(seen==set(full),"unrepresented objects")
    return items,outputs


def distance(p,a,b):
    delta=[x-y for x,y in zip(b,a,strict=True)]
    t=sum(d*(x-y) for x,y,d in zip(p,a,delta,strict=True))/(sum(d*d for d in delta) or 1)
    return math.dist(p,[y+min(1,max(0,t))*d for y,d in zip(a,delta,strict=True)])


def network(items,meta):
    points={k:v for k,v in meta["nodes"].items() if k!="ATM"}
    axes={a["axis"]:a for a in items.values() if "axis" in a}
    need(set(axes)==set(range(1,239)) and len(points)==201,"axes and nodes")
    adj={k:set() for k in points}
    for i,a in axes.items():
        s,t=a["nodes"]
        need(a["a"]==points[s] and a["b"]==points[t] and s!=t,(i,s,t))
        need(abs(math.dist(a["a"],a["b"])-a["length"])<.00005,(i,"length"))
        need((i<=196)==(a["q"] is not None),(i,"airway"))
        adj[s].add(t);adj[t].add(s)
    seen=set();stack=["A0"]
    while stack:
        k=stack.pop()
        if k not in seen:
            seen.add(k);stack.extend(adj[k]-seen)
    need(seen==set(points),"disconnected")
    for r in meta["routes"]:
        seq=r["nodes"]
        for x,y,v in zip(seq[:-1],seq[1:],r["segments"],strict=True):
            need({x,y}==set(axes[v]["nodes"]),(r["id"],x,y,v))
        need(abs(sum(axes[i]["length"] for i in r["segments"])-r["length"])<.001,r["name"])
    for node,k in [("M0","A01"),("A0","A02"),("F0","D02"),("PORT","A08")]:
        need(items["KY-"+node]["p"]==points[node],node)
        p=items[k]["p"].copy()
        if node=="PORT":p[2]+=items["V001"]["height"]/2
        need(p==points[node],node)
    return dict(nodes=len(seen),axes=len(axes),cycles=len(axes)-len(seen)+1,
                linked_collars=4,routes=len(meta["routes"]),length_m=sum(a["length"] for a in axes.values()))


def utilities(items,meta):
    if set(meta["mine"]["levels"])!={920,840,760,680,600}:
        raise ValueError("work levels")
    records=[]
    def join(key,other,port=0):
        p=items[key]["path"][port]
        trunk=items[other]["path"]
        d=min(distance(p,a,b) for a,b in zip(trunk,trunk[1:]))
        need(d<.00005,(key,other,p,d))
        records.append(d)
    for z in meta["mine"]["levels"]:
        for code in ["DR","CF","PW","FL"]:
            join(f"{code}-{z}",code+"-M",-1 if code=="DR" else 0)
        for i in range(1,6):
            k=f"FB-{z}-{i}"
            join(k,f"FL-{z}")
            stope=items[f"ST-{z}-{i:02d}"]
            airway=items[f'V{stope["airway"]:03}']
            need(stope["a"]==airway["a"] and stope["b"]==airway["b"]==items[k]["path"][-1],k)
    for i in [1,2]:
        join(f"WP-{i}","DR-M",-1)
        need(items[f"WP-{i}"]["path"][0]==items[f"WT{i}"]["p"],i)
    for k,b,j in [("PW-M","C06",0),("CF-M","C03",0),("FL-M","B04",0),("DR-M","C05",-1),("D06","D05",0),("D06","C07",-1)]:
        # A surface connection point must reach the intended plan footprint.
        pt=items[k]["path"][j]
        dest=items[b]
        need(all(abs(pt[d]-dest["p"][d])<=dest["foot"][d]/2 for d in (0,1)),(k,b))
    return dict(systems=4,branch_junctions=len(records),stope_ends=25,
                max_offset_m=max(records),surface_ends=6)


def roads(items,meta,src=None):
    roads={k:v for k,v in items.items() if v["group"]=="road"}
    adj={k:set()for k in roads}
    need(len(roads)==11 and len(meta["roads"]["links"])==11,"road count")
    count=0
    for junction in meta["roads"]["links"]:
        elevations=[]
        for code,idx,s,z in junction["links"]:
            ss,x,y,zz,_=roads[code]["profile"][idx]
            need(math.dist([ss,x,y,zz],[s,*junction["at"],z])<.00001,(code,idx,"junction"))
            elevations.append(z)
            adj[code].update(row[0] for row in junction["links"])
        need(max(elevations)-min(elevations)<.00001,junction)
    seen=set();stack=["R01"]
    while stack:
        k=stack.pop()
        if k not in seen:
            seen.add(k);stack.extend(adj[k]-seen)
    need(seen==set(roads),"road graph")
    plants=[a for a in items.values() if "foot" in a and a["id"]!="D06" and not a["id"].startswith("CV")]
    overlaps=set()
    for r in roads.values():
        prof=r["profile"]
        count+=len(prof)
        need(prof[0][0]==0 and abs(prof[-1][0]-r["length"])<1e-5,r["id"])
        for a,b in zip(prof,prof[1:]):
            need(b[0]>a[0] and abs(a[3]-b[3])/(b[0]-a[0])<=r["grade"]+.000001,r["id"])
        for _,x,y,z,_ in prof:
            for a in plants:
                if abs(z-a["p"][2])>50:continue
                e,n=a["p"][:2];w,d=a["foot"][:2]
                if math.hypot(max(0,abs(e-x)-w/2),max(0,abs(n-y)-d/2))<=r["width"]/2:
                    overlaps.add((r["id"],a["id"]))
    need(overlaps=={("R06","A08")},"sampled road footprints "+str(overlaps))
    need(roads["R06"]["profile"][-1][1:4]==items["A08"]["p"],"surface to portal")
    need(count==928 and abs(sum(r["length"] for r in roads.values())-meta["roads"]["total_m"])<1e-5,count)
    result=dict(connected=len(seen),stations=count,common_junctions=11,portal="R06 / A08")
    if src:
        rep=read(src/"道路源表/道路核查.json")
        closed=0
        for row in rep["roads"]:
            p=src/"工作区/道路三维"/row["name"]
            need(sha(p/"road.json")==row["sha256"],row["code"])
            obj=read(p/"road.json")
            need(obj["closed_ends"]==2*row["stations"] and obj["open_ends"]==[],row["name"])
            closed+=obj["closed_ends"]
            for ext,digest in obj["input_sha256"].items():
                need(sha(rel(src/"道路源表"/row["code"],row["code"]+"."+ext))==digest,(row["code"],ext))
            for k,digest in obj["files"].items():
                need(sha(rel(p,k))==digest,(p,k))
        need(closed==1856,closed)
        result["cross_section_ends"]=closed
    return result


def cad(root,require_dwg):
    rows={}
    for title in ("总图","地表","工业广场","道路","井下","地质采场",*("中段"+str(x) for x in (920,840,760,680,600))):
        d=root/"设计文件"/title
        record=read(d/"验证.json")
        r=record["cad"]
        n=read(d/"3DMine/manifest.json")
        need(n==record["native"] and n["ok"] and n["max_coordinate_delta"]<1e-6,title)
        need(sha(d/"CAD/mine.dxf")==r["dx_sha256"]==n["source_sha256"],title)
        need(sha(d/"3DMine/geometry.3dp")==r["dp_sha256"],title)
        for key,digest in n["files"].items():
            need(sha(rel(d/"3DMine",key))==digest,(title,key))
        need(r["dxf_delta_m"]<.000001 and r["units"]=="m",title)
        dwg=(d/"CAD/mine.dwg")
        if require_dwg or dwg.is_file():
            need(r["dwg_verified"] and r["dwg_roundtrip_delta_m"]<1.e-6,title)
            with dwg.open("rb") as f:
                need(f.read(6).decode("ascii")==r["dwg_header"],title)
        rows[title]=dict(dwg_present=dwg.is_file(),checked_dxf=True,checked_3dmine=True,
                         faces=n["faces"],layers=n["layers"])
    return rows


def evidence(root,meta,items,local):
    ref=meta["reference"]
    stated=read(ROOT/"f5_reference.json")
    need(ref==stated and ref["flow_axis"]=="source","source axis")
    spec=read(root/"工况/air/network.json")
    digest=hashlib.sha256(json.dumps(spec,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    need(digest==ref["spec_sha"],"different ventilation case")
    flows={int(k):v for k,v in ref["stored_flow"].items()}
    links={i["id"]:i for i in spec["airways"]}
    need(set(flows)==set(links)==set(range(1,197))|{239,240,241},"airway IDs")
    independent=read(root/"工况/air/independent.json")
    iq={a["id"]:a["flow_m3s"] for a in independent["airways"]}
    balances={p["id"]:0 for p in spec["nodes"]}
    for i,edge in links.items():
        a,b=edge["from"],edge["to"]
        balances[a]-=flows[i];balances[b]+=flows[i]
        if i<197:
            m=items[f"V{i:03}"]
            need([a,b]==m["nodes"] and abs(m["q"]-iq[i])<1e-8,i)
    delta=max(abs(f-iq[k])for k,f in flows.items())
    err=max(map(abs,balances.values()))
    need(delta<7e-6 and err<1.e-7 and abs(flows[239]-94)<1e-8,(delta,err))
    need(sorted(k for k,v in flows.items() if v<0)==[88,117,146,175],"unexpected signs")
    if local:
        import vent_bridge
        d=root/"工况/air/原生实算"
        source=d/"Yunxiu199.vsm";result=d/"YX_F5.vsm"
        need(sha(source)==ref["initial_sha"] and sha(result)==ref["return_sha"],"VSM changed")
        checked=vent_bridge.f5_compare(spec,source,result)
        need(checked["ok"] and checked["reversed_airways"]==ref["reversed_airways"] and checked["airways"]==199,"saved axes")
        for row in checked["flows"]:
            need(abs(row["saved_m3s"]-flows[row["id"]])<.000000001,row["id"])
    return dict(count=len(flows),nodes=len(balances),stored_axis_swaps=ref["reversed_airways"],
                ventilation_files_rechecked=local,max_airflow_gap_m3s=delta,max_imbalance_m3s=err)


def desk(root,meta,local):
    import sync_store as store
    import sync_roads
    work=root/"工作区"
    results={}
    for kind,key,count in [("physical","physical",238),("air","aircase",199)]:
        name=meta[key]
        status=store.status(work,name,verify=True)
        audit=store.audit(work,name)
        model=read(Path(status["folder"])/"model.json")
        need(audit["clean"] and status["state"]=="clean",name)
        need(len(model["segments"])==count and model["teaching"],kind)
        need(model["spec"]==read(root/"工况"/kind/"network.json"),kind)
        if kind=="air" and local:
            need(model["flow_source"]=="saved" and status["no"]==2,"saved version expected")
            d=work/store.ROOT/name
            need(sha(d/"工作副本/network.vsm")==meta["reference"]["return_sha"],"working VSM")
            for row in model["segments"]:
                need(abs(row["saved_m3s"]-meta["reference"]["stored_flow"][str(row["airway_id"])])<1e-9,row["airway_id"])
        results[name]=dict(version=status["no"],count=count,flow_source=model["flow_source"],clean=audit["clean"])
    report=read(root/"道路源表/道路核查.json")
    for entry in report["roads"]:
        need(sync_roads.verify(work,entry["name"],entry["sha256"])["ok"],entry["code"])
    return results


def viewer(root,meta,full):
    html=(root/"云岫铜矿三维.html").read_text("utf8")
    def embedded(key):
        s=re.search(r'<script id="'+key+r'" [^>]*>(.*?)</script>',html,re.S)
        need(s,key)
        return s[1]
    raw=base64.b64decode(embedded("model"),validate=True)
    need(hashlib.sha256(raw).hexdigest()==full["sha256"],"embedded geometry")
    view=json.loads(embedded("data"))
    need(all(view[k]==v for k,v in meta.items()),"embedded metadata")
    links=[x[0] for _,section in view["library"] for x in section]
    links.extend(view.get("roadfiles",{}).values())
    for link in links:rel(root,link)
    need(len(links)==len(set(links)), "duplicate targets")
    return dict(relative_links=len(links),inline_model_matches=True)


def run(root,skills=None,kind="local",skip_viewer=False):
    root=Path(root).resolve()
    folder=root/"设计文件"
    meta=read(folder/"模型摘要.json")
    meta["reference"]=read(ROOT/"f5_reference.json")
    local=kind=="local"
    if skills:
        from assemble import connect
        connect(Path(skills).resolve())
    items,files=verify_models(folder,meta)
    report=dict(model_files=files,network=network(items,meta),utilities=utilities(items,meta),
                roads=roads(items,meta,root if kind!="geometry" else None),
                ventilation=evidence(root,meta,items,local))
    if kind!="generated" or (folder/"总图/验证.json").is_file():
        report["drawings"]=cad(root,local)
    if kind!="geometry":
        report["sessions"]=desk(root,meta,local)
    if not skip_viewer:
        report["viewer"]=viewer(root,meta,files["云岫铜矿"])
    return dict(ok=True,case=kind,**report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--skills",type=Path,default=ROOT.parents[1]/"skills")
    parser.add_argument("--kind",choices=["local","generated","geometry"],default="generated")
    parser.add_argument("--skip-viewer",action="store_true")
    args=parser.parse_args()
    print(json.dumps(run(args.folder,args.skills,args.kind,args.skip_viewer),ensure_ascii=False,indent=2))
