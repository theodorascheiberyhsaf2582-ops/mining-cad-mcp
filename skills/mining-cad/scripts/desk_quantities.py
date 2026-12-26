"""Portable review of computed geometry, independent from the source workspace."""
from __future__ import annotations

import csv
from datetime import datetime
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
import tempfile
import uuid

from desk_report import _cell
import mine_link as L
from mine_link import need
import sync_quantities as Q
import sync_store as S


HERE=Path(__file__).resolve().parent


def _raw(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def _csv(columns, items):
    output=io.StringIO(newline="")
    writer=csv.writer(output)
    writer.writerow([title for _,title in columns])
    for r in items:
        writer.writerow([_cell(r[k]) for k,_ in columns])
    return output.getvalue().encode("utf-8-sig")


def tables(doc):
    segments=[("id","风路号"),("name","名称"),("route","路线"),("segment","路线分段"),
              ("mesh_layer","3DMine 实体层"),("body","SolidCraft 实体"),("profile","断面号"),
              ("start_node","起点"),("end_node","终点"),("length_m","轴长 m"),("area_m2","断面积 m²"),
              ("prism_m3","直棱柱 m³"),("miter_m3","接头差 m³"),("gross_m3","原生毛量 m³"),
              ("exclusive_m3","本段独占 m³"),("deduction_m3","分摊扣减 m³"),
              ("allocated_m3","均摊后体积 m³"),("count","有交体的段对数")]
    intersections=[("ids","风路号组合"),("n","相交段数"),("common_nodes","共用端点"),("volume_m3","共同交体 m³"),
                   ("east","形心东 m"),("north","形心北 m"),("level","形心高程 m")]
    layers=[("multiplicity","覆盖层数"),("intersections","组合数"),("inclusive_m3","本阶交量合计 m³"),
            ("space_m3","恰好被该层数覆盖的空间 m³"),("deduction_m3","重复量 m³")]
    return {
        "分段计量.csv":_csv(segments,doc["rows"]),
        "交体位置.csv":_csv(intersections,[dict(r,n=len(r["ids"]),east=r["center_m"][0],
              north=r["center_m"][1],level=r["center_m"][2]) for r in doc["overlaps"]]),
        "覆盖分布.csv":_csv(layers,doc["coverage"]),
        "接触待核.csv":_csv([("ids","风路号组合"),("tolerance_m3","本次数值判别阈值 m³")],doc["contacts"]),
        "排除清单.csv":_csv([("id","风路号"),("name","名称"),("length_m","长度 m"),("reason","未计入原因")],doc["excluded"])
    }


def render(doc):
    css=(HERE/"quantity.css").read_text("utf8")
    js=(HERE/"quantity.js").read_text("utf8")
    need("</script" not in js.lower() and "</style" not in css.lower(),"复核页面资源无效。")
    source=_raw(doc).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    label=escape(doc["source"]["session"],quote=True)
    return ("""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>井巷几何量复核 · """+label+"""</title><style>"""+css+"""</style></head>
<body class="q-page"><main><header><span>矿山模型工作台　/　离线复核</span><h1>井巷几何量复核</h1></header>
<div class="mq" id="mq"></div><noscript>请启用本地脚本，或用同目录下的 CSV 和 JSON 核对。</noscript>
<footer><a href="分段计量.csv">分段计量</a><a href="交体位置.csv">交体位置</a>
<a href="覆盖分布.csv">覆盖分布</a><a href="接触待核.csv">接触待核</a>
<a href="排除清单.csv">排除清单</a><a href="计量数据.json">原始数据</a>
<a href="校验清单.json">校验清单</a></footer></main>
<script id="payload" type="application/json">"""+source+"""</script>
<script>"""+js+"""</script><script>MineQuantities.mount(document.getElementById("mq"),JSON.parse(document.getElementById("payload").textContent));</script></body></html>""").encode("utf8")


def export(work,report,expected):
    data={k:v for k,v in report.items() if k!="quantity_sha256"}
    need(report["schema"]==Q.METHOD and report["quantity_sha256"]==Q._fingerprint(data)==expected,
         "计量来源、版本或交叉检查状态有变化，请重新复核。")
    parts=dict(tables(report))
    parts.update({"计量数据.json":(_raw(report)+"\n").encode("utf8"),"index.html":render(report)})
    files={name:sha256(raw).hexdigest() for name,raw in parts.items()}
    stamp=datetime.now().astimezone()
    manifest=dict(schema="mine-quantity-bundle/1",at=stamp.isoformat(timespec="seconds"),
                  quantity_sha256=expected,source=report["source"],native_sha256=report["native_sha256"],
                  files=files.copy(),production_approval=False,geometry_only=True)
    parts["校验清单.json"]=(_raw(manifest)+"\n").encode("utf8")
    files["校验清单.json"]=sha256(parts["校验清单.json"]).hexdigest()
    name="井巷复核-"+stamp.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]
    out=S.local(L.folder(work)/"工作台导出")
    out.mkdir(exist_ok=True,parents=True)
    target=S.local(out/name)
    with tempfile.TemporaryDirectory(prefix=".qty-",dir=out) as scratch:
        staging=S.local(Path(scratch)/"report")
        staging.mkdir()
        for key,raw in parts.items():
            with (staging/key).open("xb") as handle:
                handle.write(raw)
        need(S.tree(staging)==files and not target.exists(),"计量成果写入核验未通过。")
        staging.rename(target)
    return dict(ok=True,index=str(target/"index.html"),csv=str(target/"分段计量.csv"),
                manifest=str(target/"校验清单.json"),quantity_sha256=expected,files=files,
                production_approval=False,summary=report["summary"])
