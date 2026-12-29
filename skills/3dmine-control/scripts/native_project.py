"""Connect a sealed report project to fresh H-native scenes, never to an active drawing."""
from __future__ import annotations

import argparse
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import h_session
from mine_publish import publish_folder
import native_blocks
import native_geometry as geometry
import native_scene
import project_check
from project_inputs import NATIVE_OUT as OUT, NATIVE_RUNS as RUNS, RESERVED, SEALS
from report_source import _local

MANIFEST = "原生成果.json"
SCHEMA = "3dmine-native-package/1"
GRID = "成果/04_原块/质心.txt"
PLAN = "成果/03_方案/"
SOURCES = (
    ("design", "设计全图", PLAN+"geometry/design.dxf"),
    ("road", "道路与境界", "成果/06_道路/overlay.dxf"),
    ("drifts", "井巷实体", "成果/06_井巷/drifts.dxf"),
    ("drilling", "钻孔与块心", PLAN+"drilling/钻孔与块心.dxf"),
    ("blocks", "原块外形", PLAN+"exchange/blocks.dxf"),
    ("cut", "境界裁切块", PLAN+"exchange/cut.dxf"),
)
LIMITS = "工程为方案复核稿，文件核对不代表原生软件执行、专业签审或施工许可。"


def need(ok, text):
    if not ok:
        raise ValueError(text)


def _json(result):
    return (json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf8")


def _sha(data):
    return sha256(data).hexdigest()


def project_path(project_dir):
    p = _local(project_dir)
    need(p.is_dir() and p.parent != p and not any(part.casefold() in RESERVED for part in p.parts),
         "请选择已建成的单个报告项目。")
    return p


def _base(project_dir, expected=None):
    p = project_path(project_dir)
    checked = project_check.check(p, expected_sha256=expected)
    need(checked["ok"] and checked.get("baseline_sha256"), "报告项目或移交基线未通过复查。请保留原件排查。")
    baseline = checked["baseline_sha256"]
    if checked["status"] != "study":
        return p, checked, []
    state = json.loads(geometry._bytes(p / "状态.json", 1024**2))
    need(state.get("project_status") == "study" and not state.get("warnings") and state.get("balance") == "balanced",
         "需先核实项目状态、警示与矿量收支。")
    raw = geometry._bytes(p / project_check.BASELINE, 8*1024**2)
    need(_sha(raw) == baseline, "基线在复查后发生变化。")
    files = json.loads(raw)["files"]
    scenes = [(key, label, rel) for key, label, rel in SOURCES if rel in files]
    for rel in sorted(files):
        found = re.fullmatch(r"成果/03_方案/phases/(base|cap)_([0-9]{3,5})\.dxf", rel)
        if found:
            mode, n = found.groups()
            title = "基准" if mode == "base" else "能力约束"
            scenes.append((mode + "_" + n, f"{title} · 第 {int(n)} 期", rel))
    need(scenes and scenes[0][0] == "design", "项目缺少设计总图，原生步骤未开始。")
    need(len(scenes) <= 510 and sum(files[r]["bytes"] for _, _, r in scenes) <= 256*1024**2,
         "本轮视图超出独立交付上限，请按分期开采范围拆分项目。")
    need(all(files[r]["sha256"] == h_session.digest(_local(p / r), 16*1024**2) for _, _, r in scenes),
         "本轮 DXF 与基线不一致。")
    checked["has_grid"] = GRID in files
    return p, checked, scenes


def _held(p, state):
    return dict(ok=False, status=state["status"], project=p.name, teaching=state["teaching"],
                baseline_sha256=state["baseline_sha256"], folder=None, index=None, scenes=[],
                scene_count=0, block_count=0, native_sha256=None,
                summary="已核对报告文件。设计尚未完整，保留缺项和补表，未生成或启动原生方案。")


def _scene_record(key, label, source, row):
    return dict(key=key, title=label, source=source, **{k: row[k] for k in
                ("source_sha256", "points", "lines", "meshes", "faces", "layers", "bounds_xyz",
                 "view_offset_xy", "files")})


def _page(name, data):
    badge = "教学案例" if data["teaching"] else "方案复核稿"
    rows = []
    for s in data["scenes"]:
        links = "　".join(f'<a href="{s["key"]}/{n}">{n[-3:].upper()}</a>'
                        for n in ("geometry.3dp", "geometry.3ds", "geometry.3dm") if n in s["files"])
        rows.append(f'<tr><th>{escape(s["title"])}</th><td>{links}</td><td>{s["layers"]:,}</td>'
                    f'<td>{s["points"]:,}</td><td>{s["lines"]:,}</td><td>{s["meshes"]:,}</td><td>{s["faces"]:,}</td></tr>')
    blk = data["blocks"]
    grid = (f'<p><a href="model.blk">原始块体模型 BLK</a>　{blk["count"]:,} 格。品位列 {escape(blk["grade"])}。'
            '原块不含境界外裁切修正，矿量以原项目的复算表为准。</p>' if blk else
            '<p>本轮未形成可写入 BLK 的原块表。请查看设计资料和条件。</p>')
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{escape(name)} · 3DMine</title>
<style>body{{margin:0;background:#f0f5f5;color:#173933;font:16px/1.7 'Microsoft Yahei',sans-serif}}
main{{max-width:1024px;margin:auto;padding:4vw 3vw}}header{{border-top:5px solid #ba7020;padding:1em 1.5em;background:#133e39;color:#fff}}
h1{{margin:.1em 0;word-break:break-all}}header small{{color:#bde7d8}}a{{color:#066a67;text-underline-offset:4px}}
table{{border-collapse:collapse;background:#fff;width:100%;text-align:right;font-variant-numeric:tabular-nums}}th,td{{padding:.6em;border-bottom:1px solid #dae4e0;white-space:nowrap}}
td:nth-child(2),th:first-child{{text-align:left}}thead{{background:#d8eae3}}div{{overflow:auto}}code{{word-break:break-all}}footer{{font-size:.9em;color:#476058}}</style>
<main><header><small>3DMine Plus H　/　{badge}</small><h1>{escape(name)}</h1>
{len(rows)} 个原生场景　·　{(blk or {}).get('count', 0):,} 个原块</header>
<p>在 H 版里打开 3DP 可同时读取点线和三角网。首次定位偏离时执行“全屏缩放”。请另存工作副本，保留核验目录。</p>
{grid}<div><table><thead><tr><th>场景</th><th>原生文件</th><th>图层</th><th>点</th><th>线</th><th>网</th><th>三角面</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p>联合场景仅用于观察。为看清台阶，省去遮挡的地表和最高水平封盖。请使用设计全图和原始分项复核，不把叠合面、开口网或原块外形并入算量。</p>
<p>坐标沿用本轮设计，点线与网格分开保存。分期图按情景独立列出。工程条件、矿量与可施工性仍需专业复核。</p>
<footer><a href="{MANIFEST}">查看原生交付清单</a>　报告移交基线　<code>{data["baseline_sha256"]}</code></footer></main></html>""".encode("utf8")


def _emit(p, data, scenes, dest, *, create, progress):
    geometry._plain(dest, directory=True)
    rows, source_paths = [], []
    for i, (key, label, rel) in enumerate(scenes, 1):
        progress(f"{'生成' if create else '复核'} H 版场景 {i}/{len(scenes)}　{label}")
        src = _local(p / rel)
        source_paths.append((key, src))
        r = (geometry.build if create else geometry.verify)(src, dest / key)
        rows.append(_scene_record(key, label, rel, r))
    progress("按原坐标合并设计、钻孔及道路或井巷")
    assembly = native_scene.assembly(source_paths, dest/"overview", create=create)
    rows.insert(0, _scene_record("overview", "三维联合观察", assembly["sources"], assembly))
    blocks = None
    if data["has_grid"]:
        progress("按 SLOT、块长、密度与品位逐格核对 BLK")
        blocks = (native_blocks.build if create else native_blocks.verify)(_local(p / GRID), dest / "model.blk")
    names = {s["key"] for s in rows} | {"index.html", MANIFEST}
    if blocks:
        names.add("model.blk")
    obj = dict(schema=SCHEMA, project=p.name, teaching=data["teaching"], baseline_sha256=data["baseline_sha256"],
               scenes=rows, blocks=blocks, note=LIMITS)
    page = _page(p.name, obj)
    obj["index_sha256"] = _sha(page)
    content = _json(obj)
    if create:
        for name, raw in (("index.html", page), (MANIFEST, content)):
            with (dest / name).open("xb") as fd:
                fd.write(raw)
    need(set(x.name for x in dest.iterdir()) == names, "原生交付目录缺件或有外来文件。")
    need(geometry._bytes(dest / MANIFEST, 16*1024**2) == content and
         geometry._bytes(dest / "index.html", 4*1024**2) == page, "原生交付清单或首页有变化。")
    return obj, _sha(content)


def _summary(out, obj, digest, reused):
    rows = obj["scenes"]
    grid = obj["blocks"] or {}
    return dict(ok=True, status="ready", project=obj["project"], teaching=obj["teaching"], reused=reused,
                folder=str(out), index=str(out / "index.html"), native_sha256=digest,
                baseline_sha256=obj["baseline_sha256"], scene_count=len(rows), block_count=grid.get("count", 0),
                scenes=[{k:r[k] for k in ("key","title","layers","points","lines","meshes","faces")} for r in rows],
                summary=f"原生件核对通过，共 {len(rows)} 个场景、{grid.get('count', 0)} 个原块。", note=LIMITS)


def _checked(p, data, scenes, out, native_sha256, progress, reused=True):
    need(out.is_dir(), "本项目还没有原生交付件。")
    obj, sig = _emit(p, data, scenes, out, create=False, progress=progress)
    need(not native_sha256 or native_sha256.lower() == sig, "包外原生摘要与清单不一致。")
    again = project_check.check(p, expected_sha256=data["baseline_sha256"])
    need(again["ok"] and again["status"] == "study", "项目在生成或核验期间发生变化。")
    return _summary(out, obj, sig, reused)


def side_root(p, name):
    """A reserved name may already be a sealed project from an earlier release."""
    need(name in (OUT, RUNS), "原生工作目录未识别。")
    root = _local(p.parent / name)
    for folder in (root, *root.parents):
        if folder.exists():
            need(folder.is_dir() and not any(os.path.lexists(folder / x) for x in SEALS),
                 "目标位置已有项目、移交基线或运行记录，请将新一轮放在独立工作区。")
    return root


def _target(p):
    return _local(side_root(p, OUT) / p.name)


def prepare(project_dir, expected_sha256=None, progress=lambda text: None):
    """All-or-nothing sidecar publication. Repeated requests re-check immutable results."""
    progress("复查移交基线、设计状态与矿量收支")
    p, data, scenes = _base(project_dir, expected_sha256)
    if not scenes:
        return _held(p, data)
    dest = _target(p)
    if os.path.lexists(dest):
        return _checked(p, data, scenes, dest, None, progress)
    dest.parent.mkdir(exist_ok=True)
    geometry._plain(dest.parent, directory=True)
    with TemporaryDirectory(prefix=".new-", dir=dest.parent) as staging:
        tmp = Path(staging) / "data"
        tmp.mkdir()
        _, sig = _emit(p, data, scenes, tmp, create=True, progress=progress)
        answer = _checked(p, data, scenes, tmp, sig, progress, False)
        if os.path.lexists(dest):
            raise FileExistsError("已有未核对过的同名原生成果，保留两边现状。")

        def recheck():
            need(_target(p) == dest, "原生成果位置发生变化。")
            _checked(p, data, scenes, tmp, sig, progress, False)

        publish_folder(tmp, dest, recheck)
    answer.update(folder=str(dest), index=str(dest / "index.html"))
    return answer


def verify(project_dir, expected_sha256=None, native_sha256=None, progress=lambda text: None):
    p, data, scenes = _base(project_dir, expected_sha256)
    if not scenes:
        return _held(p, data)
    return _checked(p, data, scenes, _target(p), native_sha256, progress)


def source_of(project_dir, scene):
    _, _, sources = _base(project_dir)
    for key, _, rel in sources:
        if scene == key:
            return _local(Path(project_dir) / rel)
    raise ValueError("请选择本轮已有的独立源图，联合观察视图不用于精度复查。")


def open_model(project_dir, scene="design", expected_sha256=None, native_sha256=None, *, direction="default"):
    result = verify(project_dir, expected_sha256, native_sha256)
    need(result["ok"], result["summary"])
    key = "model.blk" if scene == "model" else scene + "/geometry.3dp"
    if scene == "model":
        need(result["block_count"] > 0 and direction == "default", "此项目无 BLK 或所选视角不适用于块体。")
    else:
        need(scene in {r["key"] for r in result["scenes"]}, "场景在本轮原生清单中不存在。")
    out = Path(result["folder"])
    content = geometry._bytes(out / MANIFEST, 16*1024**2)
    need(_sha(content) == result["native_sha256"], "清单已变化，停止打开。")
    meta = json.loads(content)
    sig = meta["blocks"]["sha256"] if scene == "model" else next(
        r["files"]["geometry.3dp"] for r in meta["scenes"] if r["key"] == scene)
    bounds = None if scene == "model" else next(r["bounds_xyz"] for r in meta["scenes"] if r["key"] == scene)
    return h_session.open_copy(out / key, sig, side_root(project_path(project_dir), RUNS), result, scene,
                               direction=direction, bounds=bounds)


def main():
    p = argparse.ArgumentParser(description="将已完成的报告项目生成独立 H 版工程。原件与移交基线保持不变。")
    p.add_argument("action", choices=("build","verify","open"))
    p.add_argument("project", type=Path)
    p.add_argument("--expected-sha256")
    p.add_argument("--native-sha256")
    p.add_argument("--scene", default="design")
    p.add_argument("--direction", choices=("default","iso","plan","front","side"), default="default")
    args = p.parse_args()
    try:
        if args.action == "build":
            need(args.native_sha256 is None, "首次建立不使用既有原生清单，请在 verify 时核对摘要。")
            result = prepare(args.project, args.expected_sha256)
        elif args.action == "verify":
            result = verify(args.project, args.expected_sha256, args.native_sha256)
        else:
            result = open_model(args.project, args.scene, args.expected_sha256, args.native_sha256,
                                direction=args.direction)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") or result.get("app_started") else 1


if __name__ == "__main__":
    raise SystemExit(main())
