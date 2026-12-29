"""Offline version-comparison packages. Input is always regenerated from verified sealed revisions."""
from __future__ import annotations

import csv
from datetime import datetime
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
import tempfile
import unicodedata
import uuid

import mine_link as L
from mine_link import need
import sync_store as S
from sync_model import digest

HERE=Path(__file__).resolve().parent


def _json(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+"\n"


def _display_number(value):
    """Keep the original measurement in JSON and remove arithmetic noise in CSV."""
    if not isinstance(value,float):return value
    if value==0:return 0
    rounded=round(value,9)
    if rounded!=0 and abs(rounded-value)<=5e-13:
        return int(rounded) if rounded.is_integer() else rounded
    return value


def _cell(value):
    """Guard spreadsheet strings while leaving numbers (including signed deltas) numeric."""
    if value is None:return ""
    if isinstance(value,(list,tuple)):value=" / ".join(str(_display_number(v)) for v in value)
    if not isinstance(value,str):return _display_number(value)
    clean="".join(c if c.isprintable() else " " for c in value)
    check=unicodedata.normalize("NFKC",clean).lstrip()
    if check.startswith(("=","+","-","@")):return "'"+clean
    return clean


def table(report):
    buf=io.StringIO(newline="")
    writer=csv.writer(buf)
    writer.writerow(["基准会话","基准版","对比会话","对比版","风路编号","井巷","段号","起点","终点","图层","实体",
                     "字段","单位","原值","对比值","差值（对比减基准）","对比摘要"])
    a,b=report["base"],report["target"]
    for row in report["changes"]:
        common=[a["session"],a["no"],b["session"],b["no"],row["airway_id"],row["route"],row["segment"],
                *row["nodes"],row["axis_layer"],row["body"]]
        for key,values in row["fields"].items():
            writer.writerow([_cell(x) for x in [*common,*report["labels"][key],
                values["before"],values["after"],values["delta"],report["comparison_sha256"]]])
    return buf.getvalue().encode("utf-8-sig")


def render(report):
    def code(name):
        text=(HERE/name).read_text("utf8")
        need("</script" not in text.lower() and "</style" not in text.lower(),"本机对比组件需要更新。")
        return text
    raw=_json(report).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    title=escape(report["base"]["session"]+" 与 "+report["target"]["session"]+" · 方案对比")
    title=title.replace("{","&#123;").replace("}","&#125;")
    template=(HERE/"compare.html").read_text("utf8")
    return (template.replace("{{compare.css}}",code("compare.css"))
            .replace("{{compare.js}}",code("compare.js"))
            .replace("{{title}}",title).replace("{{report}}",raw)).encode("utf8")


def export(work,report,expected):
    need(report["mode"] in ("sessions","versions") and report["comparison_sha256"]==expected
         and digest({k:v for k,v in report.items() if k!="comparison_sha256"})==expected,
         "对比摘要已变化。请先重新核对方案。")
    out=S.local(L.folder(work)/"工作台导出")
    out.mkdir(exist_ok=True,parents=True)
    stamp=datetime.now().astimezone()
    title="方案对比-"+stamp.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]
    dest=S.local(out/title)
    parts={"index.html":render(report),"逐段差异.csv":table(report),"对比数据.json":_json(report).encode("utf8")}
    files={name:sha256(data).hexdigest() for name,data in parts.items()}
    manifest=dict(schema="mine-comparison-bundle/1",at=stamp.isoformat(timespec="seconds"),
                  comparison_sha256=expected,files=files.copy(),native_solver_verified=False,production_approval=False)
    parts["校验清单.json"]=_json(manifest).encode("utf8")
    files["校验清单.json"]=sha256(parts["校验清单.json"]).hexdigest()
    with tempfile.TemporaryDirectory(prefix=".diff-",dir=out) as tmp:
        staging=S.local(Path(tmp)/"ready")
        staging.mkdir()
        for name,raw in parts.items():
            with (staging/name).open("xb") as f:f.write(raw)
        need(S.tree(staging)==files and not dest.exists(),"报告导出未通过写入核验。")
        staging.rename(dest)
    return dict(ok=True,index=str(dest/"index.html"),csv=str(dest/"逐段差异.csv"),
                manifest=str(dest/"校验清单.json"),files=files,comparison_sha256=expected,
                changed=report["summary"]["changed"])
