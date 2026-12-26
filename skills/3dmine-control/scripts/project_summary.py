"""Write the entry page and a printable, source-linked review list for a report run."""
from __future__ import annotations

import html
from pathlib import Path
from urllib.parse import quote

from design import load
from design_inputs import csv_write
from design_project import require
from project_check import LABEL

METRICS = ("入选原矿", "采出混合矿", "采出品位", "原计划生产期")
LINKS = (
    ("总说明 · Word", "设计总说明.docx"), ("方案图册 · PDF", "成果/03_方案/方案图册.pdf"),
    ("三维模型", "成果/03_方案/geometry/model.html"), ("方案主图 · DXF", "成果/03_方案/geometry/design.dxf"),
    ("年末图与分期", "成果/03_方案/phases/index.html"), ("生产计划", "成果/03_方案/parts/schedule.csv"),
    ("矿量复算", "矿量复算/index.html"), ("H 版导入说明", "成果/04_原块/导入说明.md"),
    ("原块质心 · TXT", "成果/04_原块/质心.txt"), ("四表追溯", "提取/追溯.json"),
    ("分项总览", "成果/index.html"), ("原件及摘录", "成果/01_核查/index.html"),
    ("问题清单", "成果/01_核查/问题清单.csv"), ("字段出处", "成果/01_核查/字段出处.csv"),
    ("露天补表说明", "成果/02_补表/露天/补表说明.md"), ("地下补表说明", "成果/02_补表/地下/补表说明.md"),
    ("复核任务 · CSV", "复核任务.csv"), ("本轮资料", "本轮资料.json"),
    ("项目配置", "项目.json"), ("运行状态", "状态.json"),
)
COLUMNS = ("类型", "事项", "数值", "单位", "原因或核对内容", "查看文件", "下一步")
FOLLOW = {
    "阻断": "回到原报告核实依据，找不到时向资料提供方补取，再开新一轮。",
    "未完成": "核对缺少的条件、引用版本和程序提示，修正后重建。",
    "异常": "先定位异常原因，核对适用范围和单位，再由专业人员处理。",
    "缺口": "核对原计划和给定能力，另做有依据的调整方案并复算。",
    "待补": "在包外副本中补充可追溯的原始依据或单独设计条件。",
    "复核": "对照来源页、单位和计算口径，记录复核意见。",
}
ORDER = {key: i for i, key in enumerate(FOLLOW)}
CSS = """
*{box-sizing:border-box}body{margin:0;background:#f1f4f1;color:#173439;font:16px/1.62 "Microsoft YaHei UI",sans-serif}
main{max-width:1130px;margin:28px auto;padding:0 24px}header{background:#103c42;color:#fff;padding:24px 30px;border-left:6px solid #cfa866}
h1,h2,p{margin:0 0 10px}h1{font-size:clamp(21px,3vw,30px);line-height:1.45}h2{font-size:19px;margin:24px 0 9px}
header p{color:#d1e5df}header b{color:#ffdf9d}small{display:block;color:#506c70}a{color:#065e5b;text-underline-offset:3px}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:18px 0}
article,details,footer{background:#fff;border:1px solid #d6e2df;padding:12px 17px}
article b{font-size:21px;color:#0d5959;font-variant-numeric:tabular-nums}
nav{display:flex;gap:8px;flex-wrap:wrap}nav a{padding:5px 13px;background:white;border:1px solid #a9c4c2;border-radius:4px}
table{border-collapse:collapse;width:100%;font-size:14px;background:#fff}th,td{padding:8px 11px;border-bottom:1px solid #dae4e0;vertical-align:top;text-align:left;overflow-wrap:anywhere}
th{background:#dce9e5;white-space:nowrap}td:first-child{white-space:nowrap;min-width:68px}tr.high td:first-child{font-weight:bold;color:#96401e}
section{overflow:auto}details{margin-top:10px}summary{cursor:pointer;color:#084c50}footer{margin-top:16px;font-size:14px}
code{font-family:Consolas,monospace;overflow-wrap:anywhere}h1,p,li,summary{overflow-wrap:anywhere}
@media print{body,header,header p,header b{background:white;color:black}main{margin:0;padding:0}nav{display:none}tr,article{break-inside:avoid}h2{break-after:avoid}th,td{font-size:10pt;padding:4px}}
"""


def esc(value):
    return html.escape("" if value is None else str(value))


def number(value):
    if type(value) in (int, float):
        if 0 < abs(value) < .001:
            return f"{value:.5g}"
        return f"{value:,.4f}".rstrip("0").rstrip(".")
    return esc(value)


def review_rows(data, state):
    rows = []
    for title, flag, reason, path in data["steps"]:
        if flag in ("未完成", "待补", "已阻断"):
            rows.append(["阻断" if flag == "已阻断" else flag, title, None, "", reason, path])
    rows.extend(row for row in data["rows"] if row[0] in FOLLOW)
    for warning in state["warnings"]:
        rows.append(["未完成", "运行提示", None, "", warning, ""])
    return [[kind, title, value, unit, reason, "成果/" + path if path else "成果/index.html", FOLLOW[kind]]
            for kind, title, value, unit, reason, path in sorted(rows, key=lambda row: ORDER[row[0]])]


def render(root, inputs):
    root = Path(root)
    data = load(root / "成果/project.json")
    state = load(root / "状态.json")
    tasks = review_rows(data, state)
    csv_write(root / "复核任务.csv", [COLUMNS, *tasks])
    status = state["status"]
    teaching = "教学数据" if data["teaching"] else "项目工作稿"
    title = data["name"] + " · " + data["mode"]
    metrics = {x[1]: x[2:4] for x in data["rows"] if x[0] == "计量" and x[1] in METRICS}
    result = dict(name=data["name"], mode=data["mode"], status=status, teaching=data["teaching"],
                  metrics=metrics, tasks=len(tasks), urgent=sum(ORDER[t[0]] < 4 for t in tasks),
                  first_tasks=[" · ".join(str(v) for v in row[:5] if v is not None and v != "")
                               for row in tasks[:6]])
    def link(label, rel):
        require(not Path(rel).is_absolute() and not any(c in rel for c in ":\\")
                and ".." not in Path(rel).parts and (root / rel).is_file(), "找不到成果 " + rel)
        return f'<a href="{quote(rel, safe="/")}">{esc(label)}</a>'
    primary = "".join(link(label, rel) for label, rel in LINKS if (root / rel).is_file())
    cards = "".join(f'<article><small>{esc(key)}</small><b>{number(metrics[key][0])}</b> {esc(metrics[key][1])}</article>'
                    for key in METRICS if key in metrics)
    def table(rows):
        lines = []
        for kind, item, value, unit, why, path, action in rows:
            style = ' class="high"' if ORDER[kind] < 4 else ""
            lines.append(f"<tr{style}><td>{esc(kind)}</td><td>{esc(item)}<br>{number(value)} {esc(unit)}</td>"
                         f"<td>{esc(why)}<small>{esc(action)}</small></td><td>{link('查看', path)}</td></tr>")
        return ('<section><table><thead><tr><th>类型</th><th>事项与数量</th><th>原因与下一步</th><th>依据</th></tr></thead><tbody>'
                + "".join(lines) + "</tbody></table></section>")
    sources = "".join(f"<tr><td>{esc(r['label'])}</td><td>{esc(r['name'])}</td><td>{esc(r['records'])}</td>"
                      f"<td><code>{r['sha256'][:16]}…</code></td></tr>" for r in inputs["files"])
    chunks = [f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
              f'<title>{esc(title)} · 3DMine</title><style>{CSS}</style></head><body><main><header>'
              f'<p>3DMine　/　{teaching}　/　{len(inputs["files"])} 份输入</p><h1>{esc(title)}</h1>'
              f'<b>{esc(LABEL[status])}</b><p>复核事项 {len(tasks)} 项，其中阻断、未完成、异常及缺口共 {result["urgent"]} 项。</p></header>']
    if cards:
        chunks.append('<div class="cols">' + cards + "</div>")
    if status == "blocked":
        chunks.append("<h2>先补资料</h2><p>从下表的阻断项开始，按实际开采方式取用补表。在项目目录外补齐有出处的条件，用「载入上轮」另建一轮。</p>")
    elif status == "partial":
        chunks.append("<h2>先处理未完成项</h2><p>本轮只保留已有依据的成果。请核对缺项、工况与版本后重建，勿将它们视作完整方案。</p>")
    else:
        chunks.append("<h2>成果与复核依据</h2><p>所选范围已完成试算。请分别核对原矿与混合矿、年度运输能力、工程量重复及尚未提供的专题条件。</p>")
    chunks.append("<nav>" + primary + "</nav>")
    if tasks:
        chunks.append("<h2>复核任务</h2>" + table(tasks[:10]))
        if len(tasks) > 10:
            chunks.append(f"<details><summary>展开其余 {len(tasks)-10} 项</summary>{table(tasks[10:])}</details>")
    chunks.append('<h2>输入版本</h2><section><table><thead><tr><th>用途</th><th>文件</th><th>非空项</th><th>SHA-256 前 16 位</th></tr></thead><tbody>'
                  + sources + '</tbody></table></section><small>非空项仅表示提取到的文本记录。附件或配置留空。完整摘要在本轮资料中。</small>')
    if inputs["warnings"]:
        chunks.append("<details><summary>来源和提取提示</summary><ul>" +
                      "".join(f"<li>{esc(w)}</li>" for w in inputs["warnings"]) + "</ul></details>")
    chunks.append("<footer>请保留本轮目录原貌，把修改稿和 H 版回导另存到目录外。移交时另存基线摘要，接收方用「复查项目」核对版本。"
                  "文档与模型供专业复核，不能代替实机回导、专业签审或施工依据。</footer></main></body></html>")
    with (root / "index.html").open("x", encoding="utf-8") as f:
        f.write("".join(chunks))
    return result
