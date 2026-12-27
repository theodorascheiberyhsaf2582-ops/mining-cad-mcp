"""Build the standalone, read-only west airflow comparison without vendor files."""
from copy import deepcopy
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import mine_link as L
import sync_controls as controls
import sync_model as model

BASE_SHA = "1636c1927a82466ad4c94b9bcaf3d6526109bd6ffb00a8fc67bcff1a900fdbc5"
SYMBOL = {"door": "门", "stopping": "密", "regulator": "窗", "curtain": "帘"}
LESSONS = ("V01", "V02", "V03")


def require(value, reason):
    if not value:
        raise ValueError(reason)


def load_rows():
    source = (HERE / "baseline.json").read_bytes()
    require(hashlib.sha256(source).hexdigest() == BASE_SHA, "基准存档摘要不一致")
    baseline = json.loads(source)
    lessons = json.loads((ROOT / "skills/3dmine-control/scripts/west_controls.json").read_bytes())
    require(model.digest(lessons) == controls.LESSON_DIGEST, "练习参照已变更")
    require(set(lessons["lessons"]) == set(LESSONS), "请核对本工具的版本")
    base = model.training("yunxiu_air")
    west = model.patch(base, base["spec"], {
        "node:T21": [-231, 40, 841.635], "node:J2": [-187, 40, 842.295], "edge:88:width": 5.6,
    })
    require(baseline["teaching"] and model.digest(west) == baseline["geometry_sha256"]
            == lessons["baseline_sha256"], "教学模型不匹配")
    nodes = {n["id"]: [n[k] for k in "xyz"] for n in west["nodes"]}
    ways = model.ways(west)
    require(len(ways) == 199 and {i for i in ways if i > 238} == {239, 240, 241}, "风路编号不一致")
    rows = {}
    for uid in sorted(ways):
        e = ways[uid]
        a, b = e["from"], e["to"]
        rows[uid] = {
            "id": uid, "name": e["name"].split(" ", 1)[-1], "from": a, "to": b, "a": nodes[a],
            "b": nodes[b], "w": e["width"], "h": e["height"], "base": baseline["design_m3s"][str(uid)],
        }
    vent = L.mod("vent_bridge")
    for key in ("base", *LESSONS):
        spec = deepcopy(west)
        saved = baseline["design_m3s"]
        details = {}
        if key != "base":
            lesson = lessons["lessons"][key]
            saved = lesson["native_m3s"]
            for g in lesson["expected"]:
                uid = g["airway_id"]
                details[uid] = dict(g, label=vent.VC.caption(g), symbol=SYMBOL[g["kind"]])
                model.ways(spec)[uid]["control"] = {k: v for k, v in g.items() if k != "airway_id"}
            require(len(details) == (4 if key == "V01" else 8) and saved["74"] == 0, "设施位置或密闭不一致")
            for uid, item in rows.items():
                item[key] = {"q": saved[str(uid)], "control": details.get(uid)}
        q, _ = controls._solution(vent, spec)
        require(set(saved) == {str(i) for i in ways} and q.keys() == ways.keys(), "风路号不匹配")
        err = max(abs(q[i] - saved[str(i)]) for i in ways)
        require(err < 1e-4, "存档与独立计算不符")
        print(f"{key}  {len(q)} 条风路  最大差 {err:.9f} m³/s")
    changed = [i for i, r in rows.items() if r["V02"]["control"] != r["V03"]["control"]]
    require(changed == [64], "V03 的设施变化超出 V064")
    for key in ("V02", "V03"):
        require(abs(rows[55][key]["q"] - rows[56][key]["q"] - rows[59][key]["q"]) < 1e-8,
                "T11 流量不平衡")
    return list(rows.values())


def table(rows):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    columns = ["风路号", "名称", "设计起点", "设计终点", "无设施基准Q (m³/s)"]
    for key in LESSONS:
        ref = "V02" if key == "V03" else "无设施基准"
        columns.extend(key + " " + s for s in [
            "设施", "距起点百分数 (%)", "附加R (N·s²/m⁸)", "Q (m³/s)", f"相对{ref}的 |Q| 变化 (m³/s)",
            "存档流向", "设施E (m)", "设施N (m)", "设施Z (m)",
        ])
    writer.writerow(columns)
    for x in rows:
        name = x["name"]
        if name.startswith(("=", "-", "+", "@", "\t", "\r")):
            name = "'" + name
        row = [f"V{x['id']:03d}", name, x["from"], x["to"], f"{x['base']:.10f}"]
        for key in LESSONS:
            c, q = x[key]["control"], x[key]["q"]
            require(math.isfinite(q), "风量无效")
            xyz = [""] * 3
            if c:
                row.extend([c["label"], round(c["position"] * 100),
                            "阻断" if c["state"] == "sealed" else c["resistance_ns2_m8"]])
                xyz = [f"{a+(b-a)*c['position']:.6f}" for a, b in zip(x["a"], x["b"])]
            else:
                row.extend([""] * 3)
            flow = (x["from"], x["to"]) if q > 0 else (x["to"], x["from"])
            delta = abs(q) - abs(x["V02"]["q"] if key == "V03" else x["base"])
            row.extend([f"{q:.10f}", f"{delta:.10f}", "零通流" if q == 0 else " → ".join(flow), *xyz])
        require(len(row) == len(columns) == 32, "表格列数有误")
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def build(folder):
    folder = Path(folder).absolute()
    require(folder.parent.is_dir() and not os.path.lexists(folder), "请指定新目录，保留原来的读数")
    rows = load_rows()
    template = (HERE / "reader.html").read_text("utf8")
    require(template.count("__DATA__") == 1, "页面模板不匹配")
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    files = {"index.html": template.replace("__DATA__", payload).encode("utf8"), "风量对照.csv": table(rows)}
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / "out"
        stage.mkdir()
        for name, raw in files.items():
            (stage / name).write_bytes(raw)
        require(not os.path.lexists(folder), "输出目录已经存在")
        stage.rename(folder)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("请指定新的离线对照页目录")
    build(sys.argv[1])
