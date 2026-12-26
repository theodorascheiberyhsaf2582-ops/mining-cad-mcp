"""Regenerate the offline quantity case reader from the 2.9.6 synthetic study package."""
import json, math, sys, hashlib, html
from pathlib import Path
HERE=Path(__file__).resolve().parent
def load(path):return json.loads(path.read_bytes())
def checked(root,key,data):
    sub=root/key
    pins=load(sub/"校验清单.json")["files"]
    assert set(pins)=={p.name for p in sub.iterdir() if p.name!="校验清单.json"} and data in pins
    for filename,h in pins.items():
        p=sub/filename
        assert p.resolve().parent==sub and hashlib.sha256(p.read_bytes()).hexdigest()==h
    return load(sub/data)

CASES={
    "yx0":"原始实体井巷","yx1":"T21 改线","yx2":"V088 加宽","yv0":"共用风路","yv2":"风路加宽",
    "a2":"原报告","a3":"手填断面","b0":"补充实体","b":"补充风网","c":"风路增阻","d0":"加宽实体","d":"增阻加宽","e":"回传实体"}
PAIRS={
    "bc":("b","c","只调摩擦系数"),"cd":("c","d","保留增阻后加宽"),"bd":("b0","d0","实体版加宽"),
    "reroute":("yx0","yx1","T21 节点改线"),"wide":("yx1","yx2","改线后加宽 V088"),"air":("yv0","yv2","风网中传入断面")}

def collect(root):
    data={}
    raw={}
    for tag,title in CASES.items():
        d=checked(root,tag,"计量数据.json")
        raw[tag]=d
        p=d["solidcraft"]
        assert d['teaching'] and not d['production_approval'] and p["state"]=="matched"
        s=d["summary"]
        assert math.isclose(sum(r["allocated_m3"] for r in d["rows"]),s["union_m3"],abs_tol=1e-6)
        yx=tag.startswith("y")
        lxid=1 if tag in ("a2","a3") else 6
        best=max(d["overlaps"],key=lambda r:(len(r["ids"]),yx or lxid in r["ids"],r["volume_m3"]))
        assert all(type(i) is int and 1<=i<=250 for i in best["ids"])
        assert all(isinstance(n,str) and n.isalnum() for n in best["common_nodes"])
        assert type(d["source"]["no"]) is int and int(s["segments"])==s["segments"]
        rows={r['id']:r for r in d["rows"]}
        data[tag]=dict(title=title,session=html.escape(d["source"]["session"]),version=d['source']['no'],s=s,
                       excluded=[i['id'] for i in d['excluded']],coverage=d['coverage'],shot=dict(hit=best,origin=d["origin_m"],
                       bodies=[dict(id=i,rings=rows[i]["rings"]) for i in best["ids"]]))
    for tag,(a,b,title) in PAIRS.items():
        d=checked(root,tag,"对比数据.json")
        s=d["summary"]
        assert d["teaching"] and d["quantity_basis"]==["native_3dp"]*2 and not d["production_approval"]
        assert d["base"]["revision"]==raw[a]["source"]["revision"] and d["target"]["revision"]==raw[b]["source"]["revision"]
        cells=[[r["airway_id"],r["fields"]["allocated_m3"]["delta"]] for r in d["changes"] if "allocated_m3" in r["fields"]]
        assert abs(s["union_m3"]["delta"]-math.fsum(r[1] for r in cells))<1.e-6
        data[tag]=dict(title=title,s=s,source=a,target=b,rows=cells)
    return data

def build(root):
    assert root.is_dir() and (root/'yx0').is_dir()
    data=collect(root)
    plot=(HERE.parents[1]/'skills/mining-cad/scripts/quantity.js').read_text("utf8")
    plot=plot[plot.index("const center="):plot.index("function mount(")]
    assert "function plot(" in plot and "</script" not in plot.lower()
    text=(HERE/"reader.html").read_text("utf8")
    payload=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace("<","\\u003c")
    return text.replace("/*MINE_PLOT*/",plot).replace("{{CASE_DATA}}",payload)

if __name__=="__main__":
    if len(sys.argv)!=3 or not __debug__:
        raise SystemExit("python -I -B build.py <案例根目录> <新首页.html>")
    payload=build(Path(sys.argv[1]).resolve())
    dest=Path(sys.argv[2])
    with dest.open("x",encoding="utf8",newline="\n") as f:f.write(payload)
    print(len(CASES),len(PAIRS),len(payload))
