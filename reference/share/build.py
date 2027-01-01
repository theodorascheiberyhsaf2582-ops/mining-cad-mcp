"""Build a self-contained, project-free drawing reference from the in-tree samples."""
from __future__ import annotations

from base64 import b64encode
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
REF=HERE.parent
sys.path.insert(0,str(REF))
import build_skill as skill


def coverage(editable):
    result=[]
    for key,item in editable["legend"]["items"].items():
        if "sync" not in item["fields"]:
            continue
        for name,layer in editable["layers"].items():
            fields=sorted(set(item["fields"]).intersection(layer.get("bindings",{}).get(key,[])))
            if fields:
                result.append(dict(legend=key,layer=name,fields=fields))
    return result


def targets(r,ed):
    def obj(label,fields):
        return dict(name=label,fields=sorted(set(fields)-{"items"}))
    result={"frame":obj("图框",ed["frame"]["fields"])}
    legend=ed["legend"]
    if legend["fields"]:
        result["legend"]=obj("整组图例",legend["fields"])
        for k,it in legend["items"].items():
            result["legend/"+k]=obj(r["labels"][k],it["fields"])
    for k,it in ed["layers"].items():
        result["layers/"+k]=obj(r["labels"][k],it["base"])
    return result


def drawing(entry,code,md):
    r=skill.load(skill.AI/entry["rules"])
    ed=skill.load(skill.AI/entry["check"])["editable"]
    rules={i["id"]:dict(title=i["title"],evidence=i["evidence"],source=skill.source_links(i,r["sources"]),
                        text=i["text"]) for i in r["rules"]}
    return dict(code=code,title=r["label"],scope=r["scope"],md=md,targets=targets(r,ed),
                bindings=coverage(ed),rules=rules,review=r["style_reviews"],
                limits=ed["text_limits"],values=ed["values"],maxSize=ed["size_max"])


def data():
    import share_models
    from cad_plot import SYMBOLS
    templates=skill.contents()
    index=skill.load(skill.AI/"index.json")
    images=share_models.build()
    def md(key):
        return templates["references/"+key+".md"].decode("utf-8")
    cards=[]
    for code,entry in index["sheets"].items():
        card=drawing(entry,code,md(code))
        card["ops"]=images[code]
        for op in card["ops"]:
            if op["target"] and op["target"] not in card["targets"]:
                raise ValueError("图示与可选字段不一致")
        cards.append(card)
    for key,name,note in [
        ("register","现状图盘点","露天与地下图件按组盘点，另核标注、更新和签认。"),
        ("review","试笔和影响范围","先区分图例设置与主图接管，再核对黑白笔样和逐页变化。")]:
        cards.append(dict(code=key,title=name,scope=note,md=md(key)))
    return dict(version=skill.VERSION,release=skill.CODE,cards=cards,shapes=SYMBOLS)


def html():
    def read(name):
        return (HERE/name).read_text(encoding="utf8")
    code='"use strict";\n'+read("brief.js")+"\n"+read("reply.js")+"\n"+read("viewer.js")+"\n"+read("app.js")
    if "</script" in code.lower():
        raise ValueError("无效脚本分隔符。")
    javascript=b64encode(sha256(code.encode("utf8")).digest()).decode("ascii")
    raw=json.dumps(data(),ensure_ascii=False,separators=(",",":"),allow_nan=False)
    raw=raw.replace("&",r"\u0026").replace("<",r"\u003c").replace(">",r"\u003e")
    out=read("template.html")
    for key,value in [("@STYLE@",read("page.css")),("@DIGEST@",javascript),("@SCRIPT@",code),("@DATA@",raw)]:
        if out.count(key)!=1:
            raise ValueError(key)
        out=out.replace(key,value)
    if re.search(r"(?i)(?:[a-z]:[\\/](?!/)|[\\/]users[\\/]|[a-z]:\\\\|\b[a-z]{2,16}_pat_|gh[pousr]_[a-z0-9]{28,})",out):
        raise ValueError("检查本机标识。")
    return out.encode("utf8")


def main():
    ap=argparse.ArgumentParser(description="将十张虚构示意图和文字说明生成离线网页。")
    ap.add_argument("output",type=Path,help="新的 HTML 文件名")
    dest=ap.parse_args().output
    if dest.suffix.lower()!=".html":
        ap.error("需要 .html 文件。")
    page=html()
    with dest.open("xb") as stream:
        stream.write(page)
    if dest.read_bytes()!=page:
        raise OSError("输出复核失败。")
    print(sha256(page).hexdigest(),len(page))


if __name__=="__main__":
    main()
