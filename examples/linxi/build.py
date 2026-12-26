"""Build the fixed Linxi teaching viewer from the same verified sources as the desktop.
Run with the packaged Python. No personal files or external applications are required.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
SKILLS = BASE / "skills"
DESK = SKILLS / "mining-cad/scripts"
for package in ("ventsim-control", "solidcraft-control", "3dmine-control", "mining-cad"):
    sys.path.insert(0, str(SKILLS / package / "scripts"))

import desk_linxi
import desk_studies
import wind_lab
import report_chain
from docx import Document


def need(condition, why):
    if not condition:
        raise ValueError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(work):
    inputs = desk_linxi.create(work)
    fields = dict(project="林溪教学", combined=True, report=inputs["combined"],
                  drifts=inputs["drifts"], systems=inputs["systems"], basic=True)
    planned = report_chain.preview(work, **fields)
    run = report_chain.build(work, dict(fields, input_sha256=planned["input_sha256"]))
    need(run["complete"] and run["report"]["teaching"], "教学方案未通过复核")
    report = run["report"]
    scene = desk_studies._model(work, run["project"], report["baseline_sha256"],
                                report["native"]["native_sha256"], "overlay")
    need(scene["evidence"]["located"] == scene["evidence"]["blocks"] == 24, "原块不一致")
    need(scene["totals"]["meshes"] == 32 and scene["totals"]["faces"] == 408, "实体数变化")
    raw = Document(work / inputs["combined"]).tables[3]
    table = [[c.text for c in row.cells] for row in raw.rows]
    need(len(table) == 25 and all(len(row) == 12 for row in table), "附表 4 的行列数不符")
    seen = set()
    for layer in scene["layers"]:
        for mesh, attrs in zip(layer["solids"], layer.get("properties", []), strict=False):
            if not attrs or attrs["kind"] != "block":
                continue
            name = attrs["id"]
            n = int(attrs["grade_pct_source"]["location"][5:8])
            need(2 <= n <= 25 and n not in seen, "块来源行缺失或重复")
            seen.add(n)
            row = table[n-1]
            need(row[1] == name and attrs["grade_pct_source"]["location"] == f"T004R{n:03d}C010"
                 and attrs["density_source"]["location"] == f"T004R{n:03d}C011", "原表定位不唯一")
            for i, col in enumerate(zip(*mesh[0])):
                need(math.isclose((min(col)+max(col))/2, float(row[i+2]), rel_tol=0, abs_tol=1e-6)
                     and math.isclose(max(col)-min(col), float(row[i+5]), rel_tol=0, abs_tol=1e-6),
                     "块位置或长宽高不相符")
            need(float(row[9]) == attrs["grade_pct"] and float(row[10]) == attrs["density"]
                 and row[8] == {"ore":"矿石","waste":"废石"}.get(attrs["material"], ""), "品位、物料或密度不相符")
            mass = math.prod(float(x) for x in row[5:8]) * float(row[10])
            need(math.isclose(mass, attrs["in_situ_t"]), "块量与表格复算不一致")
            attrs["row"] = n
    need(seen == set(range(2,26)), "未逐块回查表 4")
    return inputs, dict(scene=scene, table=table, design=inputs["design_sha256"],
                        metrics=report["metrics"], study=True)


def build(dest):
    dest = Path(dest).absolute()
    need(not os.path.lexists(dest) and dest.parent.is_dir(), "请提供已存在父目录下的全新输出名")
    with tempfile.TemporaryDirectory(prefix="lx-",dir=dest.parent) as temp:
        root = Path(temp)
        work = root / "工作区"
        work.mkdir()
        files, context = prepare(work)
        bundle = root / "reader"
        docs = bundle / "资料"
        docs.mkdir(parents=True)
        for key in ("combined", "report", "basis", "drifts", "systems", "vent_settings"):
            source = work / files[key]
            target = docs / source.name
            shutil.copyfile(source, target)
            need(digest(source) == digest(target), "练习文件与原件不一致")
        with (docs/"表4-矿岩块段.csv").open("x",newline="",encoding="utf-8-sig") as out:
            csv.writer(out).writerows(context["table"])
        shutil.copyfile(DESK/"vendor/THREE-LICENSE.txt", bundle/"THREE-LICENSE.txt")
        payload = json.dumps(context, ensure_ascii=False, separators=(",",":"), allow_nan=False)
        for c in ["<",">","&"]:
            payload = payload.replace(c, f"\\u{ord(c):04x}")
        html = (HERE/"reader.html").read_text("utf8")
        for name, source in (("theme",HERE/"reader.css"),("three",DESK/"vendor/three.min.js"),
                             ("view",DESK/"desk_view.js"),("scene",DESK/"report_scene.js"),
                             ("reader",HERE/"reader.js")):
            tag = "{{"+name+"}}"
            need(html.count(tag) == 1, "模板字段不匹配")
            html = html.replace(tag, source.read_text("utf8").replace("</script", "<\\/script"))
        need(html.count("{{payload}}") == 1 and str(root) not in html, "模板或工作区检查失败")
        (bundle/"index.html").write_text(html.replace("{{payload}}",payload), "utf8", newline="\n")
        (bundle/"风量对照.html").write_text(wind_lab.standalone(), "utf8", newline="\n")
        shutil.copyfile(HERE/"说明.txt", bundle/"说明.txt")
        manifest = {p.relative_to(bundle).as_posix():digest(p) for p in sorted(bundle.rglob("*")) if p.is_file()}
        need(len(manifest) == 11, "文件数量不符")
        (bundle/"SHA256SUMS.txt").write_text("".join(f"{h}  {k}\n" for k,h in manifest.items()),"utf8",newline="\n")
        need(not os.path.lexists(dest), "目的目录已存在")
        bundle.rename(dest)
        print("24 blocks checked against table 4", context["design"], manifest["index.html"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("请指定全新的林溪离线资料目录")
    build(sys.argv[1])
