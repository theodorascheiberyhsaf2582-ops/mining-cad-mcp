"""Replay verified mine study quantities on complete clipped solids, without inventing haul fronts."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path

import design_exchange as ex
from design_geometry import need

LIMITS = dict(years_per_plan=120, groups=40, blocks=20000, pieces=5000,
              faces=60000, dxf_mib=12, total_dxf_mib=192)
COLORS = {"ACTIVE": 30, "FINISH": 3, "PAST": 5, "WAIT": 9, "HOLD": 6, "NONE": 8}
BUCKET = {"ore": "O", "waste": "W", "below_cutoff": "L", "excluded_category": "X"}
MASS = ("ore_t", "waste_t", "excluded_t", "mixed_t", "mixed_contained_t",
        "loss_t", "recovered_t", "dilution_t")
MIB = 1024**2


def _digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(MIB), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify(root, work):
    """Recalculate ledgers locally. Never trust a neighbouring optional exchange directory."""
    paths = ("audit.json", "design.json", "geometry/geometry.json", "geometry/design.dxf")
    for rel in paths:
        need((root / rel).stat().st_size <= 48*MIB, f"{rel} 超过 48 MiB，请先分区")
    hashes = {rel: _digest(root / rel) for rel in paths}
    audit = ex._load(root / "audit.json")
    need(audit["status"] == "study" and not audit["errors"], "只接受审查无错误的 study 包")
    spec = ex._load(root / "design.json")
    need(spec["schema"] == "3dmine-design/2", "须用第 2 版设计包")
    need(len(spec["blocks"]) <= LIMITS["blocks"], "原块超过 20000，请按设计范围分区")
    model = ex.geo.Model(spec)
    rings = model.open_pit() if model.open else model.underground()
    need(len(model.units) <= LIMITS["groups"], "分组超过 40，请分区")
    model.choose()
    model.section(rings)
    saved = ex._load(root / "geometry/geometry.json")
    dxf_digest = hashlib.sha256(model.dxf()).hexdigest()
    geom = dict(schema="3dmine-design-geometry/2", name=model.name, mode=spec["mode"],
                crs=model.crs, z_datum=model.datum, units="m", groups=model.details,
                selection=model.selection, metrics=model.metrics)
    need(all(saved[k] == v for k, v in geom.items()) and
         dxf_digest == hashes["geometry/design.dxf"],
         "geometry 与设计复算不符，请重建同版包")
    cut = ex.cut.build(spec, work / "cut")
    parts = ex.calc.build_parts(spec, cut, work / "parts")
    cap = ex.capacity.build(spec, parts, work / "parts/groups.csv", work / "capacity")
    for series in (parts["schedule"], cap["scenario"]):
        need(len(series) <= LIMITS["years_per_plan"], "单个情景超过 120 年，请核对量纲或分区")
    for p in sorted(work.glob("*/*")):
        if p.is_file():
            hashes[p.relative_to(work).as_posix()] = _digest(p)
    _check(root, hashes)
    return model, audit, cut, parts, cap, hashes


def _check(root, hashes):
    for p in ("capacity/分组调整.csv", "capacity/能力约束试算.csv"):
        need(p in hashes or not (root / p).exists(), f"能力试算存在过期表 {p}")
    for rel, digest in hashes.items():
        need(_digest(root / rel) == digest, f"文件与复算不符或中途变化，请重建设计包 {rel}")


def _mesh(model, cut, work, groups):
    """Stable entity order in every snapshot. Preserve original world coordinates."""
    by_group = {g["group"]: g for g in groups}
    terrain_ids = {id(f): i for i, f in enumerate(model.ground, 1)}
    rows = ex._rows(work / "parts/blocks.csv")
    pairs = {(r["id"], r["group"]): (r, b) for r, b in zip(cut["parts"], rows, strict=True)}
    pieces, triangles = [], []
    faces = 0
    blocks = {r["id"]: r for r in model.spec["blocks"]}
    for bid, block, _ in model.blocks():
        source = blocks[bid]
        for unit in model.units:
            key = bid, unit.name
            if key not in pairs:
                continue
            ref, row = pairs.pop(key)
            group = by_group[unit.name]
            volumes = []
            for i, (tin, shell) in enumerate(ex._regions(unit, block, model, terrain_ids), 1):
                ts = [tuple(model.world(p) for p in t) for t in ex._triangles(shell)]
                faces += len(ts)
                need(len(pieces) < LIMITS["pieces"] and faces <= LIMITS["faces"],
                     "交网超过 5000 件或 60000 面，请分区")
                volume = ex._volume(ts)
                volumes.append(volume)
                triangles.append(ts)
                pieces.append(dict(entity=len(pieces)+1, group=unit.name, code=group["code"],
                                   id=bid, piece=i, terrain_triangle=tin, bucket=row["bucket"],
                                   category=source["category"], density=source["density"],
                                   grade_pct=source["grade_pct"], volume_m3=volume,
                                   tonnes=volume * source["density"], faces=len(ts)))
            need(volumes, f"交网为空 {key}")
            ex._equal(math.fsum(volumes), ref["volume_m3"], f"{key} 交量")
            ex._equal(math.fsum(volumes)*source["density"], float(row["tonnes"]), f"{key} 吨位")
    need(not pairs and pieces, "交量与几何分组不匹配或无交网")
    ex._equal(math.fsum(p["volume_m3"] for p in pieces), cut["total_m3"], "交网总量")
    return pieces, triangles


def _limit(value, ceiling):
    if not ceiling:
        return None
    return 0. if ex.capacity.close(value, ceiling) else max(0., value-ceiling)


def _annual(plan, series, allocation, spec, cap, groups, total):
    if not series:
        return [], []
    prod = spec["production"]["ore_per_year_t"]
    plant = spec["site"].get("plant_capacity_tpy")
    fleet = cap["metrics"].get("fleet_capacity_tpy")
    fractions = defaultdict(dict)
    key = "share" if plan == "base" else "fraction"
    for name, pairs in ex._years(allocation, series, key).items():
        for y, v in pairs:
            need(0 < v <= 1 and name not in fractions[y], "分组比例越界或重复")
            fractions[y][name] = v
    previous = defaultdict(float)
    remaining = {k: total[k] for k in MASS}
    annual, rows = [], []
    for y, s in enumerate(series, 1):
        need(s["year"] == y, "生产年序号不连续")
        filename = f"{plan}_{y:03d}.dxf"
        amounts = defaultdict(list)
        for group in groups:
            name = group["group"]
            v = fractions[y].get(name, 0.)
            start = previous[name]
            end = start + v
            need(end <= 1+1e-9, "累计份额超限 "+name)
            end = min(1., end)
            previous[name] = end
            if not group["has_mass"]:
                state = "NONE"
            elif v:
                state = "FINISH" if end >= 1-1e-12 else "ACTIVE"
            elif not start:
                state = "WAIT"
            else:
                state = "PAST" if start >= 1-1e-12 else "HOLD"
            layer = f"{plan.upper()}{y:03d}_{group['code']}_{state}"
            values = {k: group[k]*v for k in MASS}
            for k, val in values.items():
                amounts[k].append(val)
            rows.append(dict(plan=plan, year=y, file=filename, group=name, code=group["code"],
                             layer_prefix=layer, state=state, start=start, share=v, end=end,
                             left=1-end if group["has_mass"] else None,
                             remaining_mixed_t=group["mixed_t"]*(1-end), **values))
        vals = {k: math.fsum(amounts[k]) for k in MASS}
        prior = remaining["mixed_t"]
        for k, val in vals.items():
            ex._equal(val, s[k], f"{plan} 第{y}年 {k}")
            remaining[k] -= val
            if y == len(series):
                ex._equal(remaining[k] + total[k], total[k], "累计 "+k)
                remaining[k] = 0.
            need(remaining[k] >= -1e-6, "年末余量为负 "+k)
        m = vals["mixed_t"]
        grade = vals["mixed_contained_t"]*100/m if m else None
        if m:
            ex._equal(grade, s["mixed_grade_pct"], "混合品位")
        load = m + vals["waste_t"]
        fg, pg = _limit(load, fleet), _limit(m, plant)
        if plan == "cap":
            need(fg == pg == 0. and not _limit(m, prod), "试算仍超能力")
        flags = []
        for label, value, ceil in (("运输", load, fleet), ("加工", m, plant), ("计划", m, prod)):
            if ceil is None:
                flags.append(label+"未核")
            elif _limit(value, ceil):
                flags.append(label+"超限")
            elif ex.capacity.close(value, ceil):
                flags.append(label+"满额")
        annual.append(dict(plan=plan, year=y, last=y == len(series), file=filename,
                           groups=json.dumps(s["groups"], ensure_ascii=False), **vals,
                           mixed_grade_pct=grade, opening_mixed_t=prior,
                           cumulative_mixed_t=total["mixed_t"]-remaining["mixed_t"],
                           remaining_mixed_t=remaining["mixed_t"], remaining_ore_t=remaining["ore_t"],
                           remaining_waste_t=remaining["waste_t"], freight_t=load,
                           production_tpy=prod, fleet_tpy=fleet, plant_tpy=plant,
                           fleet_gap_t=fg, plant_gap_t=pg,
                           bottleneck=" · ".join(flags) or "有余量"))
    for g in groups:
        if g["has_mass"]:
            ex._equal(previous[g["group"]], 1., g["group"]+" 累计份额")
    return annual, rows


def _snapshots(out, annual, rows, pieces, triangles):
    size = 0
    for a in annual:
        current = {r["group"]: r for r in rows if r["file"] == a["file"]}
        layers, labels, data = {}, [], bytearray()
        for p, ts in zip(pieces, triangles, strict=True):
            row = current[p["group"]]
            label = row["layer_prefix"]+"_"+BUCKET[p["bucket"]]
            layers[label] = COLORS[row["state"]]
            labels.append(label)
            data.extend(ex._encode(label, ts)[0])
        need(len(layers) <= 120, "单期图层超过 120，请分区")
        raw = ex._header(layers) + data + ex._ascii(0, "ENDSEC", 0, "EOF")
        size += len(raw)
        need(len(raw) <= LIMITS["dxf_mib"]*MIB and size <= LIMITS["total_dxf_mib"]*MIB,
             "单期超过 12 MiB 或累计超过 192 MiB，请分区")
        file = out / a["file"]
        file.write_bytes(raw)
        for mesh, label, ts in zip(ex.read_meshes(file), labels, triangles, strict=True):
            need(mesh["layer"] == label and mesh["triangles"] == ts, f"{file.name} 读回不符")
    return size


NOTES = """# 分期开采复核

用本目录 index.html 切换情景、年份和分组，点选实体查原块号。播放至末年停止。
默认按标高分开展示各组，取消“分开展示”可恢复原位。模型以米计，+Z 向上，旋转与分开展示仅影响预览。

- base 使用 parts/allocation.csv 原安排，cap 使用 capacity/分组调整.csv 能力情景。两者各自从第 1 个生产年起算，互斥。缺运输或加工能力时仅显示原安排。
- phases.csv 以 plan、year 定位年度，混合矿期初减当年等于期末。矿废分列。混合品位按当年混合含量除以混合吨位，零吨时留空。运输量按混合矿加明确废石，排除块另列。未核数据为空白，末期数量采用原表。
- groups.csv 以 plan、year、code 定位组，start、share、end、left 为期初累计、当期、期末累计、剩余比例。分组跨年只分摊数量，比例不代表几何分割位置。无计量组无采掘解释。
- pieces.csv 的 entity 对应任一年度 DXF 从 1 起的 POLYFACE 顺序，id、group、piece 为原块、分组及组内该块的分片序号，terrain_triangle 为地形片号（0 表示未按地形分片）。分类与品位继承原块。体积和吨位为完整交网值，可能存在数值舍入。
- 图层 = groups.csv 的 layer_prefix 加下划线和物料码，O 入选原矿，W 明确废石，L 低于边界品位，X 类别排除。ACTIVE 当年涉及且未完，FINISH 当年完成，PAST 此前已完，WAIT 待采，HOLD 已启动本年暂停，NONE 无计量。排除块仅随组定位，不据此认定采出。
- 各期图均保留全部交网。跨期、跨情景不得累加实体量。相邻实体保留各自封面，禁止按共点跨网合并。DXF 为世界坐标三维网，未绘制年末推进界、掘进或道路变化。
- phases.json 载有基准、源文件摘要、警示、情景期数及离线核对结果。未在 3DMine 原生环境验证。课堂复核，不作施工、安全、资源分类或达产依据。
"""


def _render(out, spec, groups, annual, rows, pieces, triangles, info):
    data = dict(name=spec["name"], crs=spec["crs"], datum=spec["z_datum"],
                component=spec["basis"].get("component", ""), mode=spec["mode"],
                groups=groups, years=annual, states=rows, pieces=pieces,
                triangles=triangles, notes=info["warnings"], coverage=info["coverage_complete"])
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    need(len(encoded.encode()) <= 32*MIB, "播放数据超过 32 MiB，请分区")
    page = PAGE.replace("__SOURCE__", encoded.replace("<", "\\u003c").replace(">", "\\u003e")
                        .replace("&", "\\u0026"))
    (out / "index.html").write_text(page, encoding="utf-8")


def build(package: Path, out: Path) -> dict:
    root = Path(package).resolve(strict=True)
    out = Path(out).absolute()
    if out.exists() or out.is_symlink():
        raise FileExistsError(f"请另选新目录 {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="phases-", dir=out.parent) as temp:
            work = Path(temp)
            model, audit, cut, parts, cap, hashes = _verify(root, work)
            spec = model.spec
            geom = {r["group"]: r for r in model.details}
            groups = []
            for i, r in enumerate(cap["groups"], 1):
                g = geom[r["group"]]
                has_mass = any(r[k] > 0 for k in ("ore_t", "waste_t", "excluded_t"))
                groups.append(dict(**r, code=f"G{i:03d}", zmin=g["zmin"], zmax=g["zmax"],
                                   has_mass=has_mass))
            annual, states, plans = [], [], {}
            for plan, series, file in (("base", parts["schedule"], "parts/allocation.csv"),
                                       ("cap", cap["scenario"], "capacity/分组调整.csv")):
                a, s = _annual(plan, series, work/file, spec, cap, groups, parts["metrics"])
                if a:
                    plans[plan] = len(a)
                    annual.extend(a)
                    states.extend(s)
            need("base" in plans, "缺可回放的生产期")
            pieces, triangles = _mesh(model, cut, work, groups)
            dest = work / "replay"
            dest.mkdir()
            size = _snapshots(dest, annual, states, pieces, triangles)
            for filename, records in (("phases.csv", annual), ("groups.csv", states),
                                      ("pieces.csv", pieces)):
                ex._write_csv(dest / filename, records)
            warnings = list(dict.fromkeys([*parts["warnings"], *cap["warnings"], *audit.get("notices", [])]))
            info = dict(schema="3dmine-design-phases/2", name=spec["name"], mode=spec["mode"],
                        crs=spec["crs"], z_datum=spec["z_datum"], units="m", basis=cut["basis"],
                        plans=plans, years=len(annual), groups=len(groups), pieces=len(pieces),
                        faces=sum(p["faces"] for p in pieces), volume_m3=cut["total_m3"],
                        mixed_t=parts["metrics"]["mixed_t"], dxf_bytes=size,
                        coverage_complete=cut["coverage_complete"] and parts["metrics"]["measured_complete"],
                        warnings=warnings, sources=hashes, limits=LIMITS,
                        verification="年度分摊与总量、交网体积、逐期图层及三角面坐标离线读回")
            (dest / "复核说明.md").write_text(NOTES, encoding="utf-8")
            _render(dest, spec, groups, annual, states, pieces, triangles, info)
            info["sha256"] = {p.name: _digest(p) for p in sorted(dest.iterdir())}
            info["files"] = [*info["sha256"], "phases.json"]
            (dest / "phases.json").write_text(json.dumps(info, ensure_ascii=False, indent=2,
                                                        allow_nan=False)+"\n", encoding="utf-8")
            _check(root, hashes)
            if out.exists() or out.is_symlink():
                raise FileExistsError(f"输出已存在 {out}")
            dest.rename(out)
            return info
    except (KeyError, IndexError, TypeError, ArithmeticError, csv.Error, RecursionError) as e:
        raise ValueError(f"分期输入不完整或几何异常，{e}") from e


def main():
    parser = argparse.ArgumentParser(description="从 study 设计包生成离线年度分期复核及逐年裁切网图")
    parser.add_argument("package", type=Path, help="完整设计包目录")
    parser.add_argument("out", type=Path, help="新建输出目录")
    args = parser.parse_args()
    try:
        r = build(args.package, args.out)
    except (ValueError, OSError) as e:
        parser.error(str(e))
    print(json.dumps({k: r[k] for k in ("plans", "groups", "pieces", "faces", "mixed_t",
                                         "coverage_complete", "dxf_bytes")}, ensure_ascii=False))


PAGE = r"""<!doctype html><html lang="zh-CN"><meta charset=utf-8>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>分期开采复核</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f4ee;color:#172d34;font:14px/1.55 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1460px;margin:auto;padding:20px 3vw 36px}
header,nav,.bar,.pair,footer{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
h1,h2,p{margin:0}h1{font-size:clamp(20px,2.5vw,32px);letter-spacing:.03em}h2{font-size:16px}
small,summary{color:#536970;font-size:13px}header small,header b{letter-spacing:.12em}
a{color:#096564;text-underline-offset:4px}button,select{font:inherit;border:1px solid #c2cfc9;border-radius:6px;color:#1c4144;background:#fff;padding:7px 12px;cursor:pointer}
button:hover,select:hover{border-color:#108574}button:disabled{opacity:.42;cursor:default}button.on,#play{color:#fff;background:#106d65;border-color:#106d65}
nav{margin:16px 0 12px;justify-content:flex-start}input{accent-color:#158775;cursor:pointer}input[type=range]{flex:1;min-width:100px}
#year{font-size:17px}#dx{margin-left:auto}
.stats{display:grid;grid-template-columns:repeat(5,1fr);gap:1px;border:1px solid #dbe2dd;background:#dbe2dd;border-radius:9px;overflow:hidden}
.stats div{background:white;padding:12px 16px}.stats b{display:block;font-size:clamp(17px,1.8vw,26px);font-weight:640}
.stats div:first-child{background:#e0f4e9;color:#075247}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(310px,31%);gap:14px;margin:14px 0;align-items:start}
article{border-radius:10px;background:#112732;color:#e2f1f2;overflow:hidden}
article .bar{padding:12px 16px}article select,article button{padding:5px 9px;background:#1c3a47;color:#eaf7f6;border-color:#47646d;max-width:190px}
article small{color:#a9c3cc}canvas{display:block;touch-action:none;width:100%;height:clamp(340px,46vh,570px);cursor:grab;background:radial-gradient(ellipse,#203f4b 0,#112732 80%)}
#legend{display:flex;gap:15px;flex-wrap:wrap;padding:0 16px;color:#d7e8e7;font-size:13px}
#legend i{display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:5px}
#pick{padding:11px 16px;min-height:45px;color:#f4dda7;background:#0b202a;overflow-wrap:anywhere}
aside,details,.ledger{background:white;border:1px solid #dce5df;padding:15px 17px;border-radius:10px}
#tracks{max-height:300px;overflow:auto;margin:8px 0 15px}
.track{display:block;width:100%;padding:8px 4px;border:0;border-radius:4px;text-align:left}.track:hover,.focus{background:#edf5f2}
.meter{height:8px;border-radius:3px;background:#e7ecec;overflow:hidden;margin:5px 0}
.meter>span{display:inline-block;height:100%;vertical-align:top}
#load{margin-top:10px}.warning{color:#a1341c}#note{padding:9px 0;color:#765020}
#bars{display:flex;gap:5px;overflow:auto;padding-top:9px}.column{min-width:82px;flex:1;padding:6px 9px;white-space:nowrap}
.column.sel{border-color:#138475;background:#e9f7ef}.column span{display:block;text-align:left}
#foot{margin-top:10px}details{margin-top:14px}summary{cursor:pointer}
@media(max-width:900px){.layout{grid-template-columns:1fr}.stats{grid-template-columns:repeat(3,1fr)}main{padding:14px}.stats div{padding:10px}}
@media(max-width:540px){.stats{grid-template-columns:repeat(2,1fr)}.stats div:last-child{grid-column:span 2}.bar{gap:6px}canvas{height:325px}#dx{margin-left:0}article select{max-width:140px}}
</style>
<main>
<header><div><small id="kind"></small><h1 id="name"></h1></div>
<div><button id="base" class="on">原安排</button> <button id="cap">能力约束试算</button></div></header>
<nav><button id="prev" aria-label="上一年">◀</button><button id="play">播放</button><button id="next" aria-label="下一年">▶</button>
<b id="year"></b><input type=range min=0 step=1 aria-label="生产年" id="slider">
<select id="speed" aria-label="播放速度"><option value=3000>3 秒 / 年</option><option value=1500>1.5 秒 / 年</option><option value=6000>6 秒 / 年</option></select>
<a id="dx" download>年度 DXF ↓</a></nav>
<div class="stats" id="stats"></div>
<section class="layout">
<article>
<div class="bar"><select id="focus" aria-label="分组"><option value="">全部分组</option></select>
<select id="paint" aria-label="着色"><option value="state">按进度</option><option value="bucket">按矿废</option></select>
<label><input type=checkbox checked id="explode">分开展示</label>
<button id="top">俯视</button><button id="reset">复位</button></div>
<canvas id="view" aria-label="裁切网三维预览"></canvas>
<div id="legend"></div><div class="bar"><small>拖动旋转 · 滚轮缩放 · 点块查量</small><small id="viewInfo"></small></div>
<div id="pick"></div></article>
<aside>
<div class="pair"><h2>分组进度</h2><small>蓝色累计至上年 · 橙色当年</small></div><div id="tracks"></div>
<h2>年度能力校核</h2><div id="load"></div>
<p id="note"></p><small id="change"></small>
</aside></section>
<div class="ledger"><div class="pair"><h2>混合矿年度对比 <small>单位 t</small></h2><small id="balance"></small></div>
<div id="bars"></div><div id="foot"></div></div>
<details><summary>计量依据、缺项与限制</summary><p id="crs"></p><ul id="warnings"></ul></details>
<footer style="margin-top:14px"><small>课堂复核 · 分组份额仅表示数量，完整交网不代表年末推进界。排除块仅随组显示。</small>
<div><a href="phases.csv">年度表</a>　<a href="groups.csv">分组表</a>　<a href="pieces.csv">实体索引</a>　<a href="复核说明.md">说明</a></div></footer>
</main>
<script type="application/json" id="source">__SOURCE__</script>
<script>
'use strict';
const D=JSON.parse(document.getElementById('source').textContent);
const $=id=>document.getElementById(id),txt=(id,s)=>$(id).textContent=s;
const fmt=(v,n=2)=>v==null?'—':v.toLocaleString('zh-CN',{maximumFractionDigits:n});
const pct=v=>fmt(v*100,2)+'%',clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
function el(root,tag,text='',cls=''){let n=document.createElement(tag);n.textContent=text;n.className=cls;root.append(n);return n}
function pair(root,a,b){let row=el(root,'div','','pair');el(row,'b',a);el(row,'span',b);return row}
function meter(root,parts){let m=el(root,'div','','meter');for(let [f,c] of parts){let n=el(m,'span');n.style.width=clamp(f*100,0,100)+'%';n.style.background=c}}
const state={ACTIVE:['当年未完','#ffb04b'],FINISH:['当年完成','#62dfaf'],PAST:['此前完成','#578bc5'],WAIT:['待采','#acbecd'],HOLD:['暂停','#ca8dd6'],NONE:['无计量','#748688']};
const bucket={ore:['原矿','#ffba61'],waste:['废石','#71c4e5'],below_cutoff:['低品位排除','#cd9ee0'],excluded_category:['类别排除','#b7b8be']};
const schedules={base:D.years.filter(a=>a.plan==='base'),cap:D.years.filter(a=>a.plan==='cap')};
let plan='base',step=0,timer=0,now,rows,selected=-1;
const canvas=$('view'),ctx=canvas.getContext('2d'),focus=$('focus');
const groups=new Map(D.groups.map(g=>[g.code,g])),levels=[...new Set(D.groups.map(g=>g.zmin))].sort((a,b)=>a-b);
for(let g of D.groups){let opt=el(focus,'option',g.group+' · '+fmt(g.zmin)+'–'+fmt(g.zmax)+' m');opt.value=g.code}
txt('kind',(D.mode==='open'?'露天台阶':'地下采场')+'　 /　 分期开采复核　·　'+(D.coverage?'计量覆盖完整':'仅计已覆盖部分'));
txt('name',D.name);txt('crs',D.crs+'　'+D.datum+'　'+D.component);
for(let w of D.notes)el($('warnings'),'li',w);
if(!schedules.cap.length){$('cap').disabled=true;txt('cap','缺能力试算')}
function update(){
 const all=schedules[plan];step=clamp(step,0,all.length-1);now=all[step];
 rows=new Map(D.states.filter(r=>r.file===now.file).map(r=>[r.code,r]));
 for(let p of ['base','cap'])$(p).className=plan===p?'on':'';
 $('prev').disabled=step===0;$('next').disabled=now.last;$('slider').max=all.length-1;$('slider').value=step;
 txt('year','第 '+now.year+' / '+all.length+' 年'+(now.last?' · 末期':''));
 $('dx').href=now.file;
 let root=$('stats');root.replaceChildren();
 for(let [a,b] of [['混合矿 / t',fmt(now.mixed_t)],['入选原矿 / t',fmt(now.ore_t)],['明确废石 / t',fmt(now.waste_t)],['混合品位 / %',fmt(now.mixed_grade_pct,4)],['年末剩余混合矿 / t',fmt(now.remaining_mixed_t)]]){
 let item=el(root,'div');el(item,'small',a);el(item,'b',b)}
 root=$('tracks');root.replaceChildren();
 for(let [code,r] of rows){
 let g=groups.get(code),b=el(root,'button','','track'+(focus.value===code?' focus':''));
 pair(b,r.group,state[r.state][0]+'　'+(g.has_mass?pct(r.end):'—'));
 meter(b,[[r.start,'#578bc5'],[r.share,'#ee9938']]);
 el(b,'small',fmt(g.zmin)+'–'+fmt(g.zmax)+' m　当年 '+pct(r.share)+' · 混合矿 '+fmt(r.mixed_t)+' t');
 b.onclick=()=>{focus.value=focus.value===code?'':code;focus.onchange()}}
 root=$('load');root.replaceChildren();
 for(let [label,v,c,gap] of [['计划',now.mixed_t,now.production_tpy,0],['加工',now.mixed_t,now.plant_tpy,now.plant_gap_t],['运输',now.freight_t,now.fleet_tpy,now.fleet_gap_t]]){
 let line=pair(root,label,fmt(v)+' / '+fmt(c)+' t');meter(root,[[c?v/c:0,gap?'#cf5231':'#148278']]);
 if(gap)el(root,'small','缺口 '+fmt(gap)+' t','warning')}
 txt('note',now.bottleneck);
 const other=schedules[plan==='base'?'cap':'base'][step];
 txt('change',other?'与'+(plan==='base'?'能力试算':'原安排')+'同年相比，混合矿变化 '+fmt(now.mixed_t-other.mixed_t)+' t。':schedules.cap.length?'另一情景无对应年份。':'能力参数未全，仅回放原安排。');
 txt('balance','期初 '+fmt(now.opening_mixed_t)+' − 当年 '+fmt(now.mixed_t)+' = 期末 '+fmt(now.remaining_mixed_t)+' t');
 root=$('bars');root.replaceChildren();
 for(let [i,a] of all.entries()){
 let b=el(root,'button','','column'+(i===step?' sel':''));el(b,'span','第 '+a.year+' 年');
 meter(b,[[a.mixed_t/a.production_tpy,'#148278']]);el(b,'span',fmt(a.mixed_t));
 b.onclick=()=>go(i);if(i===step)root.scrollLeft=Math.max(0,b.offsetLeft-root.offsetLeft-root.clientWidth/2)}
 txt('foot','累计混合矿 '+fmt(now.cumulative_mixed_t)+' t　·　当年损失 '+fmt(now.loss_t)+' t　·　混入 '+fmt(now.dilution_t)+' t　·　排除 '+fmt(now.excluded_t)+' t　·　余原矿 '+fmt(now.remaining_ore_t)+' t　·　余废石 '+fmt(now.remaining_waste_t)+' t');
 legend();draw()
}
function stop(){clearInterval(timer);timer=0;txt('play','播放')}
function go(i){stop();step=i;update()}
$('prev').onclick=()=>go(step-1);$('next').onclick=()=>go(step+1);$('slider').oninput=e=>go(+e.target.value);
$('play').onclick=()=>{if(timer)return stop();if(now.last)go(0);if(now.last)return;txt('play','暂停');
 timer=setInterval(()=>{step++;update();if(now.last)stop()},+$('speed').value)};
$('speed').onchange=stop;
for(let p of ['base','cap'])$(p).onclick=()=>{plan=p;go(step)};
focus.onchange=()=>{selected=-1;update()};
function legend(){let root=$('legend');root.replaceChildren();
 let byState=$('paint').value==='state';
 for(let [k,[s,c]] of Object.entries(byState?state:bucket)){
 if(byState?![...rows.values()].some(r=>r.state===k):!D.pieces.some(r=>r.bucket===k))continue;
 let t=el(root,'span');el(t,'i').style.background=c;t.append(s)}}
$('paint').onchange=()=>{legend();draw()};$('explode').onchange=draw;

let yaw=.55,pitch=.46,zoom=1,hits,drag=null,queued=false;

function draw(){
 let w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
 let scale=Math.min(window.devicePixelRatio||1,2,Math.sqrt(1250000/(w*h)));
 let W=canvas.width=Math.round(w*scale),H=canvas.height=Math.round(h*scale);
 let im=ctx.createImageData(W,H),buf=im.data,depth=new Float64Array(W*H).fill(-Infinity);
 hits=new Int32Array(W*H).fill(-1);
 let ids=[],level=$('explode').checked&&!focus.value&&levels.length>1;
 let lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
 for(let [i,p] of D.pieces.entries()){
 if(focus.value&&p.code!==focus.value)continue;
 ids.push(i);for(let tri of D.triangles[i])for(let a of tri)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],a[k]);hi[k]=Math.max(hi[k],a[k])}}
 txt('viewInfo',(level?'按标高分开 · 示意':'原位')+'　'+ids.length+' 件');
 if(!ids.length){txt('pick','本组无有效交网。');return}
 let center=hi.map((v,k)=>(v+lo[k])/2),gap=level?Math.max(hi[0]-lo[0],hi[1]-lo[1])*.26:0;
 let ca=Math.cos(yaw),sa=Math.sin(yaw),cb=Math.cos(pitch),sb=Math.sin(pitch);
 let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
 function project([x,y,z],lift){
 x-=center[0];y-=center[1];z+=lift-center[2];
 let u=x*ca-y*sa,v=x*sa+y*ca,r=-v*sb-z*cb;
 xmin=Math.min(u,xmin);xmax=Math.max(u,xmax);ymin=Math.min(r,ymin);ymax=Math.max(r,ymax);
 return [u,r,z*sb-v*cb]}
 let polys=[];
 for(let i of ids){
 let p=D.pieces[i],r=rows.get(p.code),lift=gap*levels.indexOf(groups.get(p.code).zmin);
 let color=$('paint').value==='state'?state[r.state][1]:bucket[p.bucket][1];
 if(selected===i)color='#fff4bc';
 let rgb=[1,3,5].map(k=>parseInt(color.slice(k,k+2),16));
 for(let tri of D.triangles[i])polys.push([i,rgb,tri.map(p=>project(p,lift))])}
 let s=.88*zoom*Math.min(W/(xmax-xmin),H/(ymax-ymin));
 let screen=([x,y,z])=>[W/2+(x-(xmin+xmax)/2)*s,H/2+(y-(ymin+ymax)/2)*s,z*s];
 for(let [id,rgb,points] of polys){
 let [a,b,c]=points.map(screen),x=b[0]-a[0],y=b[1]-a[1],u=c[0]-a[0],v=c[1]-a[1],det=x*v-y*u;
 if(det>=-1e-8)continue;
 let l=Math.max(0,Math.floor(Math.min(a[0],b[0],c[0]))),r=Math.min(W-1,Math.ceil(Math.max(a[0],b[0],c[0])));
 let t=Math.max(0,Math.floor(Math.min(a[1],b[1],c[1]))),d=Math.min(H-1,Math.ceil(Math.max(a[1],b[1],c[1])));
 let z=b[2]-a[2],q=c[2]-a[2],nx=y*q-z*v,ny=z*u-x*q;
 let shade=.72+.27*Math.max(0,(.3*nx+.55*ny-.79*det)/Math.hypot(nx,ny,det));
 for(let j=t;j<=d;j++)for(let i=l;i<=r;i++){
 let dx=i+.5-a[0],dy=j+.5-a[1],m=(v*dx-u*dy)/det,n=(x*dy-y*dx)/det;
 if(m<0||n<0||m+n>1)continue;
 let idx=j*W+i,Z=a[2]+m*z+n*q;if(depth[idx]>=Z)continue;
 depth[idx]=Z;hits[idx]=id;
 for(let k=0;k<3;k++)buf[4*idx+k]=rgb[k]*shade;buf[4*idx+3]=255}}
 for(let i=0;i<hits.length;i++)if(hits[i]>=0&&(hits[i]!==hits[i+1]||hits[i]!==hits[i+W])){
 for(let k=0;k<3;k++)buf[4*i+k]*=.44}
 ctx.putImageData(im,0,0);
 ctx.save();ctx.scale(scale,scale);ctx.font='12px system-ui';ctx.textAlign='center';
 for(let [label,X,Y,color] of [['X',ca,-sa*sb,'#ffab85'],['Y',-sa,-ca*sb,'#8adebd'],['Z',0,-cb,'#89c9ff']]){
 if(Math.hypot(X,Y)<.05)continue;
 ctx.beginPath();ctx.strokeStyle=ctx.fillStyle=color;ctx.moveTo(45,h-41);ctx.lineTo(45+X*25,h-41+Y*25);ctx.stroke();ctx.fillText(label,45+X*35,h-37+Y*35)}
 ctx.restore();
 if(selected<0)txt('pick','点选交网可查看原块号、分片、完整交量和品位。年度总量始终按全部分组计算。');
 else{let p=D.pieces[selected],r=rows.get(p.code);txt('pick','#'+p.entity+'　'+p.id+' / '+p.group+' / 分片 '+p.piece+'　'+bucket[p.bucket][0]+' · '+p.category+'　'+fmt(p.volume_m3,3)+' m³　'+fmt(p.tonnes,3)+' t　'+fmt(p.grade_pct,4)+' %　'+r.layer_prefix+'　组内当年 '+pct(r.share))}
}
function schedule(){if(!queued){queued=true;requestAnimationFrame(()=>{queued=false;draw()})}}
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag={x:e.clientX,y:e.clientY,yaw,pitch}};
canvas.onpointermove=e=>{if(!drag)return;
 yaw=drag.yaw+(e.clientX-drag.x)*.008;pitch=clamp(drag.pitch+(e.clientY-drag.y)*.008,-1.57,Math.PI/2);schedule()};
canvas.onpointerup=e=>{if(drag&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4){
 let box=canvas.getBoundingClientRect(),i=Math.floor((e.clientX-box.left)*canvas.width/box.width),j=Math.floor((e.clientY-box.top)*canvas.height/box.height);
 selected=hits[j*canvas.width+i]??-1;schedule()}drag=null};
canvas.onpointercancel=()=>drag=null;
canvas.onwheel=e=>{e.preventDefault();zoom=clamp(zoom*Math.exp(-e.deltaY*.001),.5,5);schedule()};
$('reset').onclick=()=>{yaw=.55;pitch=.46;zoom=1;focus.value='';selected=-1;$('explode').checked=true;update()};
$('top').onclick=()=>{yaw=0;pitch=Math.PI/2;zoom=1;$('explode').checked=false;draw()};
window.addEventListener('resize',schedule);update();
</script></html>
"""

if __name__ == "__main__":
    main()
