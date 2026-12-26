"""Offline teaching lab for open-pit schedules and mine workings (V49-68,78-80).

Coordinates use local metres. No product API, CAD application or network required.
"""
import argparse
from collections import Counter
import csv
import heapq
import io
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from html import escape

if __package__:
    from .geometry_to_dxf import to_dxf
else:
    from geometry_to_dxf import to_dxf

DEFAULT = {
    "grades": [[0, 0, 0, 15, 22, 16, 0, 0, 0],
               [0, 0, 12, 29, 40, 30, 10, 0, 0],
               [0, 0, 16, 18, 61, 11, 12, 0, 0]],
    "block_m": [20, 16, 10], "slice_m": 2.5, "top_m": 110,
    "ore_t_m3": 2.7, "rock_t_m3": 2.4, "unit_value": 140, "recovery": .9,
    "ore_cost_t": 12, "rock_cost_t": 10, "factors": [.7, 1, 1.4],
    "scenario": 2, "annual_blocks": 4,
    "front_m": 180, "depth_m": 60, "advance_m": [10, 14, 12],
    "adjust_m": 4, "ramp_run_m": 130, "road_width_m": 6, "flare": .6,
    "nodes": {"A": [0, 0, 10], "B": [50, 0, 5], "C": [50, 32, 8],
              "D": [110, 0, 0], "E": [80, 44, 3]},
    "arcs": [["A", "B", 2], ["B", "D", 2], ["A", "C", 1],
             ["C", "D", 1], ["C", "E", 1.2], ["E", "D", 1.3], ["C", "B", 1]],
    "closed": [], "origin": "A", "destination": "D",
    "span_m": 4.4, "wall_m": 1.8, "rise_m": 1.4, "arc_steps": 12,
    "offsets": [[0, 0, 52, 2.2, 2.1, 1.4, 1.9], [10, 0, 51.7, 2.4, 2.2, 1.3, 1.8],
                [20, 0, 51.5, 2.0, 2.1, 1.5, 1.6], [30, 0, 51, 2.1, 2.3, 1.4, 1.9]],
    "four_points": None, "waist": None, "waist_height_m": 1,
    "radius_m": 15, "turns": 2, "grade_pct": 8, "leg_m": 50,
    "levels": 3, "interval_m": 24, "rooms": 3, "pillar_m": 3,
    "development_m": 60, "stopes_per_period": 2,
}
PIT = "剖面沿 Y 等厚挤出，固定相邻列台阶约束，未计算三维坡角、折现或生产可行性。"
SHORT = "独立的水平矩形台阶练习，未接入现状 DTM、原生月计划或实际采掘边界。"
UNDER = "直线测段，断面垂直 X，按同序点连接。拟合轮廓不能代替密测或支护设计。"
DEMO = "局部坐标示意，不作净空、转弯或工程安全判定。"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def near(a, b, message):
    require(math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-7), f"{message} ({a} / {b})")


def num(x, lo, hi, name):
    require(type(x) in (float, int) and lo <= x <= hi, f"{name} 超界或非有限数")


def seq(row, lo, hi, name):
    require(isinstance(row, list) and lo <= len(row) <= hi, name + " 长度不符")
    return row


def params(config):
    if config is None:
        config = {}
    require(isinstance(config, dict) and not (config.keys()-DEFAULT.keys()), "参数应为对象且不能有未知键")
    c = {**DEFAULT, **config}
    for k, hi in {"scenario": 7, "annual_blocks": 60, "arc_steps": 32, "turns": 4,
                  "levels": 6, "rooms": 8}.items():
        require(type(c[k]) is int, k+" 须为整数")
        num(c[k], {"arc_steps": 4, "levels": 2}.get(k, 1), hi, k)
    for k, v in DEFAULT.items():
        if k == "top_m":
            num(c[k], -5000, 5000, k)
        elif k == "recovery":
            num(c[k], .001, 1, k)
        elif k == "adjust_m":
            num(c[k], -1000, 1000, k)
        elif k in ("wall_m", "rise_m", "span_m", "waist_height_m"):
            num(c[k], .1, 30, k)
        elif k == "grade_pct":
            num(c[k], .1, 100, k)
        elif type(v) in (float, int):
            num(c[k], .001, 10000, k)
    require(c["arc_steps"] % 2 == 0, "arc_steps 须为偶数，以保留拱顶")
    require(c["radius_m"] > c["span_m"]/2, "回转半径小于或等于半跨")
    for x in seq(c["block_m"], 3, 3, "block_m"):
        num(x, .1, 1000, "块尺寸")
    a = c["block_m"][2]/c["slice_m"]
    require(1 <= round(a) and abs(round(a)-a) < 1e-8, "台阶高与子层不对齐")
    for f in seq(c["factors"], 2, 7, "factors"):
        num(f, .001, 10, "方案系数")
    require(c["factors"] == sorted(set(c["factors"])) and c["scenario"] <= len(c["factors"]),
            "系数须严格递增，方案从 1 起")
    n = None
    for row in seq(c["grades"], 1, 4, "grades"):
        for g in seq(row, 4, 11, "grades 行"):
            num(g, 0, 100, "矿石品位百分数")
        require(n is None or len(row) == n, "网格行宽不一致")
        n = len(row)
    return c


def line(layer, pts, closed=False):
    return dict(type="polyline", layer=layer, vertices=list(pts), closed=closed)


def face(layer, a, b, c):
    return dict(type="triangle", layer=layer, vertices=[a, b, c])


def point(layer, p):
    return dict(type="point", layer=layer, vertices=[p])


def rect(x0, y0, x1, y1, z):
    return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]


def svg(title, sub, body, h=450):
    data = (f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{h}" '
            f'viewBox="0 0 960 {h}" role="img"><title>{escape(title)}</title>'
            f'<rect width="960" height="{h}" fill="#f2f6f8"/>'
            '<g font-family="Microsoft YaHei, sans-serif" fill="#143650">'
            f'<text x="36" y="43" font-size="24" font-weight="bold">{escape(title)}</text>'
            f'<text x="36" y="74" font-size="15">{escape(sub)}</text>{body}'
            f'<text x="36" y="{h-18}" font-size="13" fill="#47677c">'
            '教学示意　/　局部米制　/　非工程设计</text></g></svg>')
    ET.fromstring(data)
    return data


def project(title, sub, paths, mode="iso", h=480):
    def xy(p):
        x, y, z = p
        if mode == "xy":
            return x, -y
        if mode == "yz":
            return y, -z
        if mode == "xz":
            return x, -z
        return x-.64*y, .32*x+.42*y-z
    coords = [xy(p) for _, ps, _, _ in paths for p in ps]
    xs, ys = zip(*coords)
    s = min(850/max(1e-7, max(xs)-min(xs)), (h-160)/max(1e-7, max(ys)-min(ys)))
    def pt(p):
        x, y = xy(p)
        return f"{480+s*(x-(max(xs)+min(xs))/2):.3f},{(h+54)/2+s*(y-(max(ys)+min(ys))/2):.3f}"
    body = []
    for col, ps, w, filled in paths:
        points = " ".join(map(pt, ps))
        tag = "polygon" if filled else "polyline"
        fill = col if filled else "none"
        body.append(f'<{tag} points="{points}" fill="{fill}" fill-opacity=".15" '
                    f'stroke="{col}" stroke-width="{w}" stroke-linejoin="round"/>')
    return svg(title, sub, "".join(body), h)


class Lab:
    """Prepare all files in memory, validate, then publish a new directory once."""
    def __init__(self):
        self.files, self.index = {}, {}

    def put(self, name, data):
        require(name not in self.files and data, "文件重复或为空 "+name)
        self.files[name] = data

    def table(self, name, fields, rows):
        stream = io.StringIO(newline="")
        w = csv.writer(stream)
        w.writerow(fields.split())
        count = 0
        for row in rows:
            require(len(row) == len(fields.split()), name+" 表宽")
            w.writerow([format(n, ".12g") if type(n) is float else n for n in row])
            count += 1
        require(count, name+" 空表")
        self.put(name, "\ufeff"+stream.getvalue())

    def dxf(self, name, entities):
        self.put(name, to_dxf(dict(schema="3dmine-geometry/1", objects=entities)))

    def add(self, v, effect, files, check, limit):
        require(v not in self.index and all(f in self.files for f in files.split()), f"V{v} 索引")
        self.index[v] = dict(effect=effect, files=files.split(), check=check, limit=limit)


def optimize(values):
    """1-D dynamic programming with depth as the state. Zero depth beyond both ends."""
    rank = lambda r: (round(r[0], 7), -sum(r[1]), r[1])
    previous = {0: (0, ())}
    for col in values:
        new = {}
        for d, gain in enumerate([0]+[sum(col[:k+1]) for k in range(len(col))]):
            options = [(score+gain, prof+(d,)) for q, (score, prof) in previous.items()
                       if abs(d-q) <= 1]
            if options:
                new[d] = max(options, key=rank)
        previous = new
    return max((r for d, r in previous.items() if d <= 1), key=rank)


def feasible(n, m, prefix=(), prev=0):
    if len(prefix) == n:
        yield prefix
        return
    for k in range(max(0, prev-1), min(m, prev+1, n-len(prefix))+1):
        yield from feasible(n, m, prefix+(k,), k)


def runs(ids):
    active = []
    for i in sorted(ids):
        if active and i != active[-1]+1:
            yield active
            active = []
        active.append(i)
    if active:
        yield active


def stage_paths(prof, dx, dy, h, top, layer):
    """Upper/lower breaklines for a row of columns, ends closed against original grade."""
    result = []
    for j in range(max(prof)):
        for ids in runs(i for i, k in enumerate(prof) if j < k):
            for r, suffix in ((j, "TOP"), (j+1, "TOE")):
                result.append(line(layer+f"_B{j+1}_{suffix}",
                                   rect(ids[0]*dx, 0, (ids[-1]+1)*dx, dy, top-h*r), True))
    return result


def plan(lab, c):
    grades, factors = c["grades"], c["factors"]
    dx, dy, h = c["block_m"]
    top = c["top_m"]
    n, m, vol = len(grades[0]), len(grades), dx*dy*h
    keys = [(i, j) for j in range(m) for i in range(n)]
    ids = {(i, j): f"B{j+1}C{i+1}" for i, j in keys}
    tonnes, costs, revenue, required = {}, {}, {}, {}
    values, blockrows = {}, []
    for ij in keys:
        i, j = ij
        g = grades[j][i]
        tonnes[ij] = vol*(c["ore_t_m3"] if g else c["rock_t_m3"])
        costs[ij] = tonnes[ij]*(c["ore_cost_t"] if g else c["rock_cost_t"])
        revenue[ij] = tonnes[ij]*c["unit_value"]*g/100*c["recovery"]
        required[ij] = [(k, j-1) for k in (i-1, i, i+1)] if j else []
        values[ij] = [revenue[ij]*f-costs[ij] for f in factors]
        blockrows.append([ids[ij], (i+.5)*dx, dy/2, top-h*(j+.5), "矿" if g else "岩", g,
                          tonnes[ij], revenue[ij], costs[ij],
                          " ".join(ids.get(k, "越界禁采") for k in required[ij]), *values[ij]])
    lab.table("49_blocks.csv", "块号 X_m Y_m Z_m 矿岩 品位_pct 吨位 基准收入 成本 前置块 "+
              " ".join(f"S{k+1}_净值" for k in range(len(factors))), blockrows)
    near(sum(tonnes[p] for p in keys),
         vol*sum(c["ore_t_m3"] if g else c["rock_t_m3"] for row in grades for g in row), "原模吨位")
    lab.add(49, "建立矿岩块、净值字段和上层三块前置关系", "49_blocks.csv parameters.json",
            f"{len(keys)} 块，单块 {vol:g} m³，网格合计 {sum(tonnes.values()):.3f} t，按密度重算相符。", PIT)

    def metrics(blocks):
        ore = sum(tonnes[p] for p in blocks if grades[p[1]][p[0]])
        rock = sum(tonnes[p] for p in blocks if not grades[p[1]][p[0]])
        grade = sum(tonnes[i, j]*grades[j][i] for i, j in blocks)/ore if ore else ""
        return ore, rock, grade

    candidates, scenarios, outlines = [], [], []
    count = 0
    for k, factor in enumerate(factors):
        best, prof = optimize([[values[i, j][k] for j in range(m)] for i in range(n)])
        picked = [p for p in keys if p[1] < prof[p[0]]]
        require(all(set(required[p]).issubset(picked) for p in picked), "前置关系不满足")
        # Independent audit uses the slope bound and economic input fields directly.
        brute, count = -math.inf, 0
        for test in feasible(n, m):
            score = sum(revenue[i, j]*factor-costs[i, j] for i, d in enumerate(test) for j in range(d))
            brute = max(brute, score)
            count += 1
        near(brute, best, "穷举最优值")
        if candidates:
            require(set(candidates[-1][1]) <= set(picked), "候选范围未嵌套")
        ore, rock, grade = metrics(picked)
        scenarios.append([k+1, factor, len(picked), ore, rock, grade, rock/ore if ore else "",
                          best, count, brute, " ".join(map(str, prof))])
        candidates.append((prof, picked))
        outlines += stage_paths(prof, dx, dy, h, top, f"S{k+1}")
    lab.table("51_cases.csv", "方案 收入系数 块数 矿_t 岩_t 矿石品位_pct 剥采比_t每t 净值 可行剖面数 穷举最大值 各列深度_层", scenarios)
    choice = c["scenario"]
    prof, blocks = candidates[choice-1]
    require(blocks, "选定情景最优解为空坑，无法继续排产。请检查情景与净值输入。")
    lab.dxf("50_pits.dxf", outlines)
    lab.put("51_cases.svg", scenario_plot(candidates, scenarios, n, m, choice))
    lab.add(50, "按相邻列高差约束求最优境界并绘制分层上下边线", "50_pits.dxf 51_cases.csv",
            f"每种情景穷举 {count} 个可行剖面与动态规划比较，最优值一致，前置缺失 0。", PIT)
    lab.add(51, "比较嵌套坑的剥采比、吨位、品位与未折现净值", "51_cases.svg 51_cases.csv 50_pits.dxf",
            f"逐列核对 {len(factors)} 组包含关系，选块数依次为 {'、'.join(str(r[2]) for r in scenarios)}，采用方案 {choice}。", PIT)

    benches, cut, schedule = [], [], []
    capacity = c["annual_blocks"]
    slices = round(h/c["slice_m"])
    for j in range(max(prof)):
        group = [p for p in blocks if p[1] == j]
        benches.append([j+1, top-h*j, top-h*(j+1), slices, len(group), vol*len(group), *metrics(group)])
    near(sum(row[5] for row in benches), sum(prof)*vol, "台阶汇总")
    lab.table("52_benches.csv", "台阶 顶_m 底_m 子层数 块数 体积_m3 矿_t 岩_t 品位_pct", benches)
    lab.dxf("52_benches.dxf", stage_paths(prof, dx, dy, h, top, "PIT"))
    lab.add(52, "生成分台阶边线与矿岩量，检查子层对齐", "52_benches.dxf 52_benches.csv",
            f"{max(prof)} 级，每级 {slices} 个子层，分层合计 {sum(prof)*vol:g} m³，与选中块体积一致。", PIT)
    seen, reports, stages, ends, details = set(), [], [], [], []
    for year, off in enumerate(range(0, len(blocks), capacity), 1):
        group = blocks[off:off+capacity]
        for p in group:
            i, j = p
            require(p not in seen and set(required[p]) <= seen, "排产重复或时序错误")
            seen.add(p)
            schedule.append([year, len(seen), ids[p], top-h*(j+1), i*dx, (i+1)*dx, dy,
                             *metrics([p]), values[p][choice-1]])
        for j in sorted({p[1] for p in group}):
            layer = [p for p in group if p[1] == j]
            details.append([year, j+1, len(layer), len(layer)*vol, *metrics(layer)])
            for row in runs(i for i, q in layer):
                cut.append(line(f"Y{year}_B{j+1}", rect(row[0]*dx, 0, (row[-1]+1)*dx, dy,
                                                      top-h*(j+1)), True))
        ore, rock, grade = metrics(group)
        start = sum(tonnes[p] for p in blocks[off:])
        end = sum(tonnes[p] for p in blocks if p not in seen)
        near(start-ore-rock, end, "年度平衡")
        reports.append([year, start, len(group), ore, rock, grade, end, len(seen)*vol])
        depths = [sum(i == a for a, b in seen) for i in range(n)]
        ends.extend(stage_paths(depths, dx, dy, h, top, f"Y{year}"))
        stages.append((depths, group))
    require(seen == set(blocks) and tuple(depths) == prof, "终期境界不符")
    lab.table("53_cuts.csv", "期 台阶 块数 体积_m3 矿_t 岩_t 品位_pct", details)
    lab.dxf("53_cuts.dxf", cut)
    lab.add(53, "按台阶及年容量切成连续块带，生成当期闭合范围", "53_cuts.dxf 53_cuts.csv",
            f"{len(blocks)} 块组成 {len(cut)} 条分期带，无重复、漏采或倒置前置次序。", PIT)
    lab.table("54_years.csv", "期 期初_t 本期块数 采矿_t 剥岩_t 矿石品位_pct 期末_t 累计采出_m3", reports)
    lab.dxf("54_ends.dxf", ends)
    frames = []
    for r, (depths, group) in zip(reports, stages):
        frame = year_plot(r, depths, group, grades, dx, h, top)
        frames.append(frame)
        lab.put(f"54_Y{r[0]:02}.svg", frame)
    lab.put("54_play.html", play(frames))
    lab.add(54, "年末平面、分期剖面、矿岩报告与可逐帧播放的动画",
            "54_play.html 54_ends.dxf 54_years.csv "+" ".join(f"54_Y{k+1:02}.svg" for k in range(len(frames))),
            f"{len(frames)} 帧与年报期数相同，逐期质量平衡，期末余量 {end:g} t，末帧深度逐列等于选定坑。", PIT)
    lab.table("55_schedule.csv", "期 序号 块号 底_m 起X_m 止X_m 宽_m 矿_t 岩_t 矿石品位_pct 净值", schedule)
    near(sum(r[-1] for r in schedule), scenarios[choice-1][7], "总净值")
    lab.add(55, "建立长期单块回采顺序，挂接期号、吨位、品位和价值", "55_schedule.csv 54_years.csv 49_blocks.csv",
            f"每期至多 {capacity} 块，重算总净值 {sum(r[-1] for r in schedule):.3f}，与情景表相符。",
            "上层优先、同层从左到右。容量按整块，未优化配矿、运力或现金流。")


def scenario_plot(cases, rows, n, m, choice):
    body = []
    for k, ((prof, _), r) in enumerate(zip(cases, rows), 1):
        y = 106+120*(k-1)
        tag = "  ·  选用" if k == choice else ""
        body.append(f'<text x="36" y="{y+18}" font-size="18">方案 {k}　× {r[1]:g}{tag}</text>'
                    f'<text x="36" y="{y+48}">采出 {r[2]} 块　净值 {r[7]:,.1f}</text>'
                    f'<text x="36" y="{y+74}">矿 {r[3]:,.0f} t　岩 {r[4]:,.0f} t</text>')
        for i, d in enumerate(prof):
            for j in range(m):
                color = "#14837b" if j < d else "#d5e1e8"
                body.append(f'<rect x="{380+i*540/n}" y="{y+j*84/m}" fill="{color}" '
                            f'width="{540/n-2}" height="{84/m-2}" rx="2"/>')
    return svg("候选境界对比  /  X–Z 剖面", "青色为选中块，浅灰为保留块。每列从地表向下计层，格网不按比例。",
               "".join(body), 145+120*len(cases))


def year_plot(r, depths, group, grades, dx, h, top):
    n, m = len(depths), len(grades)
    sx, sy = 798/n, 160/m
    body = ['<text x="36" y="125">平面</text><text x="36" y="226">剖面</text>']
    for i, d in enumerate(depths):
        x = 120+i*sx
        body.append(f'<rect x="{x}" y="98" width="{sx-1}" height="46" fill="#d1e4e5"/>'
                    f'<text x="{x+sx/2}" y="126" text-anchor="middle" font-size="13">{top-d*h:g}</text>')
        for j in range(m):
            col = ("#ed9c39" if (i, j) in group else "#fff" if j < d else
                   "#22857f" if grades[j][i] else "#aabac8")
            body.append(f'<rect x="{x}" y="{198+j*sy}" width="{sx-1}" height="{sy-1}" fill="{col}"/>')
    body.append(f'<text x="120" y="172" font-size="14">列宽 {dx:g} m　台阶高 {h:g} m　平面数字为年末台面高程（m）</text>'
                '<text x="120" y="390">橙色  本期采出　　 白色  此前采出　　 绿色  原位矿　　 灰色  原位岩</text>')
    return svg(f"第 {r[0]} 年末  /  台面高程与剖面",
               f"采矿 {r[3]:,.1f} t　剥岩 {r[4]:,.1f} t　选定坑剩余 {r[6]:,.1f} t　累计采出 {r[7]:,.1f} m³",
               "".join(body))


def play(frames):
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>年末推进回放</title><style>
body{max-width:960px;margin:4vh auto;background:#102c3e;color:white;font:16px 'Microsoft YaHei',sans-serif}
section{overflow:auto}svg{width:100%;height:auto}button{padding:.5em 1em;margin:.6em;border:0;
font-size:16px;border-radius:6px;background:#c2e8db;color:#143650}input{width:33%;vertical-align:middle}
</style><body><section>"""+"".join(f'<div class="frame">{f}</div>' for f in frames)+"""</section>
<div id="controls" hidden><button id="back">上一年</button><button id="toggle">播放</button>
<button id="next">下一年</button><input aria-label="选择年度" id="year" type="range" min="1" value="1">
<output id="counter"></output></div><noscript>脚本停用，已按年度排列全部图。</noscript><script>
const $=id=>document.getElementById(id), frames=Array.from(document.querySelectorAll('.frame'));
let i=0,timer=null;
function show(k){i=(k+frames.length)%frames.length;
 frames.forEach((el,j)=>el.hidden=j!==i);
 $('year').value=i+1; $('counter').textContent=(i+1)+' / '+frames.length;}
function stop(){clearInterval(timer);timer=null;$('toggle').textContent='播放';}
$('toggle').onclick=()=>{if(timer!==null)stop();else{
 timer=setInterval(()=>show(i+1),1400);$('toggle').textContent='暂停';}};
$('back').onclick=()=>{stop();show(i-1)};$('next').onclick=()=>{stop();show(i+1)};
$('year').max=frames.length;$('year').oninput=e=>{stop();show(+e.target.value-1)};
show(0);$('controls').hidden=false;</script></body></html>"""


def routes(lab, c):
    nodes, arcs, s, t = c["nodes"], c["arcs"], c["origin"], c["destination"]
    require(isinstance(nodes, dict) and 2 <= len(nodes) <= 100, "节点数量")
    for name, p in nodes.items():
        require(isinstance(name, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,14}", name), "节点名")
        for x in seq(p, 3, 3, "节点"):
            num(x, -1e6, 1e6, "节点坐标")
    require(isinstance(s, str) and isinstance(t, str) and s in nodes and t in nodes and s != t, "起终点")
    closed = set()
    for row in seq(c["closed"], 0, 500, "closed"):
        a, b = seq(row, 2, 2, "封闭弧")
        require(type(a) is str and type(b) is str, "封闭弧端点")
        closed.add((a, b))
    edges, entities, graph, paths, rows = {}, [], {q: [] for q in nodes}, [], []
    for row in seq(arcs, 1, 500, "arcs"):
        a, b, fee = seq(row, 3, 3, "有向边")
        num(fee, .001, 1e4, "费用率")
        require(type(a) is str and type(b) is str and a in nodes and b in nodes and
                (a, b) not in edges, "有向边重复或节点缺失")
        pts = [nodes[a], nodes[b]]
        d = math.dist(*pts)
        require(d > 0, "零长道路")
        blocked = (a, b) in closed
        edges[a, b] = d, d*fee
        if not blocked:
            graph[a].append(b)
        entities.append(line("BLOCKED" if blocked else "ROAD", pts))
        paths.append(("#a2afbe", pts, 2, False))
        rows.append([a, b, *pts[0], *pts[-1], d, fee, "封闭" if blocked else "开放"])
    require(closed <= set(edges), "封闭弧不在路网")
    lab.table("58_arcs.csv", "起 终 X0 Y0 Z0 X1 Y1 Z1 长_m 费率每米 状态", rows)

    def solve(k):
        best, prev, heap = {s: 0}, {}, [(0, s)]
        while heap:
            val, a = heapq.heappop(heap)
            if val > best[a]:
                continue
            for b in graph[a]:
                d = val+edges[a, b][k]
                if d < best.get(b, math.inf):
                    best[b], prev[b] = d, a
                    heapq.heappush(heap, (d, b))
        require(t in best, "目标不可达，请检查单行与封路")
        cost = {q: math.inf for q in nodes}
        cost[s] = 0
        for _ in range(len(nodes)-1):
            for (a, b), w in edges.items():
                if (a, b) not in closed:
                    cost[b] = min(cost[b], cost[a]+w[k])
        near(cost[t], best[t], "Bellman-Ford 核对")
        route = [t]
        while route[-1] != s:
            route.append(prev[route[-1]])
        route.reverse()
        sums = [sum(edges[a, b][j] for a, b in zip(route, route[1:])) for j in (0, 1)]
        near(sums[k], best[t], "路径回溯")
        pts = [nodes[q] for q in route]
        paths.append((("#137872", "#e08028")[k], pts, 6-k*3, False))
        entities.append(line(("MIN_DIST", "MIN_COST")[k], pts))
        return ["最短" if not k else "最低费", " → ".join(route), *sums]
    a, b = solve(0), solve(1)
    lab.table("58_compare.csv", "目标 路线 三维长_m 总费用", [a, b])
    lab.dxf("58_routes.dxf", entities)
    lab.put("58_routes.svg", project("运输路线  /  平面投影", f"绿 · 最短 {a[1]}　　橙 · 最低费 {b[1]}" if
                                    max(len(a[1]), len(b[1])) < 28 else "绿 · 最短　橙 · 最低费　详细顺序见路线表",
                                    paths, "xy"))
    lab.add(58, "在有向路网上分别按三维里程与费用寻路", "58_routes.svg 58_compare.csv 58_arcs.csv 58_routes.dxf",
            f"Dijkstra 与 Bellman-Ford 一致，最短 {a[2]:.3f} m，最低费 {b[3]:.3f}。",
            "只在显式节点接通，按弧单向通行。费率为示例，未接原生运输模块。")


def area(poly):
    return sum(x*v-y*u for (x, y), (u, v) in zip(poly, poly[1:]+poly[:1]))/2


def short(lab, c):
    length, width = c["front_m"], c["depth_m"]
    h, top = c["block_m"][2], c["top_m"]
    bottom, advance = top-h, seq(c["advance_m"], 1, 12, "advance_m")
    for step in advance:
        num(step, .01, width, "月进尺")
    adj = c["adjust_m"]
    require(sum(advance) <= width and 0 < advance[-1]+adj and sum(advance)+adj <= width, "推进越界或反向")
    region = rect(0, 0, length, width, top)
    near(area([p[:2] for p in region])*h, length*width*h, "台阶体积")
    lab.dxf("56_domain.dxf", [line("LIMIT", region, True), line("TOE", [(0, 0, bottom), (length, 0, bottom)]),
                              line("CONTACT", [(length*.6, 0, top), (length*.6, width, top)])])
    lab.table("56_params.csv", "工作线长_m 可推宽_m 顶_m 底_m 矿界X_m 月进尺_m 末端改动_m",
              [[length, width, top, bottom, .6*length, " ".join(map(str, advance)), adj]])
    lab.add(56, "定义月计划台阶、连续坡底线和矿岩分界", "56_domain.dxf 56_params.csv",
            f"闭环面积 {length*width:g} m²，标高差 {h:g} m，推进原案和调整案均未越界。", SHORT)
    labs, bands, results, paths = [], [], [], [("#90a7b6", region, 1, True)]
    y = 0
    for i, d in enumerate(advance, 1):
        toe = [(0, y, bottom), (length, y, bottom)]
        labs.append(line(f"TOE_{i-1}", toe))
        paths.append(("#1d7480", toe, 2, False))
        for which, offset in ([("BASE", 0), ("EDIT", adj)] if i == len(advance) else [("BASE", 0)]):
            # Domain footprint bounded by the old toe and a straight new toe.
            footprint = [(0, y, bottom), (length, y, bottom), (length, y+d+offset, bottom), (0, y+d, bottom)]
            a = area([p[:2] for p in footprint])
            near(a, length*(d+offset/2), "月带面积")
            ore = length*.6*(d+.3*offset)*h
            rock = length*.4*(d+.8*offset)*h
            near(ore+rock, a*h, "矿岩分区")
            results.append([i, which, y, y+d, y+d+offset, a, a*h, ore*c["ore_t_m3"],
                            rock*c["rock_t_m3"], (length*y+a)*h, (length*(width-y)-a)*h])
            bands.append(line(f"{which}_{i}", footprint, True))
            if which == "EDIT":
                paths.append(("#e48333", footprint[2:], 4, False))
        y += d
    final = [(0, y, bottom), (length, y, bottom)]
    labs.extend([line(f"TOE_{len(advance)}", final), line("ADVANCE", [(length/2, 0, top), (length/2, y, top)])])
    paths.append(("#1d7480", final, 2, False))
    lab.dxf("57_lines.dxf", labs)
    lab.dxf("78_bands.dxf", bands)
    lab.put("78_bands.svg", project("月度工作线  /  沿 +Y 推进", "底端为原坡底，青色为原案，橙色为末月右端调整后的位置。",
                                    paths, "xy"))
    lab.table("78_bands.csv", "期 版本 起Y_m 末左Y_m 末右Y_m 面积_m2 采出_m3 矿_t 岩_t 累计_m3 余量_m3", results)
    near(sum(r[6] for r in results[:-1]), results[-2][-2], "原案累计")
    near(sum(r[6] for r in results[:-2])+results[-1][6], results[-1][-2], "调整案累计")
    lab.add(57, "生成逐月工作线和推进方向，检查端帮范围", "57_lines.dxf 78_bands.svg 56_params.csv",
            f"{len(advance)+1} 条工作线按 +Y 严格递增，原案合计进尺 {y:g} m。", SHORT)
    lab.add(78, "沿坡底切月度采掘带，调整末月单个端点后分区重算", "78_bands.dxf 78_bands.csv 78_bands.svg",
            f"调整案较原案改变 {results[-1][6]-results[-2][6]:+.3f} m³，两案均核对带面积、矿岩合计及累计采量。",
            SHORT+"矿岩由固定直线分区，密度取合成参数，未推算品位。")
    ramp(lab, c, length, width, h, top)


def ramp(lab, c, length, width, h, top):
    run, b, k = c["ramp_run_m"], c["road_width_m"], c["flare"]
    require(run < length and b+2*k*h < width, "坡道或沟口越出台阶")
    y, f, end = width/2, b/2, top-h
    axis = [(0, y, top), (run, y, end), (length, y, end)]
    lanes = [line("RAMP", axis[:2]), line("LINK", axis[1:]),
             line("TARGET_TOE", [(length, 0, end), (length, width, end)])]
    for sign in (-1, 1):
        lanes.append(line("EDGE", [(x, yy+sign*f, z) for x, yy, z in axis]))
    lanes.extend([face("DECK", (x, y-f, z), (x2, y-f, z2), (x2, y+f, z2))
                  for (x, _, z), (x2, _, z2) in zip(axis, axis[1:])])
    lanes.extend([face("DECK", (x, y-f, z), (x2, y+f, z2), (x, y+f, z))
                  for (x, _, z), (x2, _, z2) in zip(axis, axis[1:])])
    lab.dxf("79_road.dxf", lanes)
    near(math.dist(*axis[:2])**2, run**2+h**2, "坡道斜长")
    # Cut against a flat surface, closed at the downstream control section.
    a, d = (0, y-f, top), (0, y+f, top)
    p, q = (run, y-f, end), (run, y+f, end)
    u, v = (run, y-f-k*h, top), (run, y+f+k*h, top)
    tris = [(a, u, v), (a, v, d), (a, d, q), (a, q, p), (a, p, u), (d, v, q),
            (p, q, v), (p, v, u)]
    vol = solid_volume(tris)
    exact = run*(b*h/2+k*h*h/3)
    near(vol, exact, "出入沟闭合体积")
    lab.dxf("80_trench.dxf", [line("CREST", [a, u, v, d], True), line("BED", [a, p, q, d], True)]
            +[face("CUT", *tri) for tri in tris])
    lab.put("80_trench.svg", project("出入沟与接续便道  /  轴测示意", "蓝色为沟口，绿色为沟底，橙色为纵坡中线和水平便道。",
                [("#2c6a9e", [a, u, v, d], 2, True), ("#147e76", [a, p, q, d], 2, True),
                 ("#657c93", [p, u, v, q], 1, True), ("#ec882a", axis, 3, False)]))
    lab.table("80_sections.csv", "里程_m 底高程_m 深_m 沟底宽_m 沟口宽_m 挖方面积_m2",
              [[run*t, top-h*t, h*t, b, b+2*k*h*t, h*t*(b+k*h*t)] for t in (0, .25, .5, .75, 1)])
    lab.add(79, "生成降坡段、同高便道与目标坡底，分层输出中边线和路面", "79_road.dxf 80_trench.svg",
            f"降坡 {h:g} m，平距 {run:g} m，纵坡 {-100*h/run:.3f}%，便道长 {length-run:g} m，接点重合。",
            SHORT+"此处接入的是独立布置的 X 正向端帮。")
    lab.add(80, "开挖变深梯形沟，生成沟底、闭合外圈和分站断面表", "80_trench.dxf 80_sections.csv 80_trench.svg",
            f"沟末深 {h:g} m，顶宽 {b+2*k*h:g} m，封闭三角网 {vol:.3f} m³，与断面积积分相符。",
            SHORT+"下游为计量截面，接续便道另层，不计便道土方。")


def solid_volume(triangles):
    """Oriented volume with a translated integration origin and directed edge audit."""
    usage = Counter()
    origin = triangles[0][0]
    terms = []
    for tri in triangles:
        for a, b in zip(tri, tri[1:]+tri[:1]):
            usage[a, b] += 1
        (a, b, c), (d, e, f), (g, h, i) = [tuple(x-y for x, y in zip(p, origin)) for p in tri]
        terms.append(a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g))
    require(all(count == 1 and usage[v, u] == 1 for (u, v), count in usage.items()), "网格开边或方向错")
    vol = math.fsum(terms)/6
    require(vol > 0, "闭合体朝向或体积异常")
    return vol


def sweep(rings):
    count = len(rings[0])
    require(len(rings) >= 2 and all(len(r) == count for r in rings), "断面点数不同")
    triangles = []
    for first, second in zip(rings, rings[1:]):
        for i in range(count):
            a, b = first[i-1], first[i]
            d, e = second[i-1], second[i]
            triangles += [(a, b, e), (a, e, d)]
    for i in range(1, count-1):
        triangles += [(rings[0][0], rings[0][i+1], rings[0][i]),
                      (rings[-1][0], rings[-1][i], rings[-1][i+1])]
    return triangles, solid_volume(triangles)


def arch(span, wall, rise, steps):
    """Three internally tangent circles. Angles start at the right springing point."""
    a, r = span/2, rise*.6
    require(.1*a <= rise < .99*a and wall > 0, "拱高应为半跨的 10% 以上、99% 以下，直墙须为正")
    R = ((a-r)**2+rise**2-r**2)/(2*(rise-r))
    beta = math.atan2(R-rise, a-r)
    arcs = [(a-r, wall, r, 0, beta), (0, wall+rise-R, R, beta, math.pi-beta),
            (r-a, wall, r, math.pi-beta, math.pi)]
    pts, exact = [(-a, 0), (a, 0), (a, wall)], 2*a*wall
    for x, z, radius, start, stop in arcs:
        # Green's integral for the arc segment, relative to the springing line.
        exact += .5*(radius**2*(stop-start)+radius*x*(math.sin(stop)-math.sin(start))
                     +radius*(z-wall)*(math.cos(start)-math.cos(stop)))
        for i in range(1, steps+1):
            angle = start+(stop-start)*i/steps
            pts.append((x+radius*math.cos(angle), z+radius*math.sin(angle)))
    pts[-1] = (-a, wall)
    pts[2+steps+steps//2] = (0, wall+rise)
    near(math.hypot(a-r, R-rise), R-r, "三心拱内切")
    near(math.dist(pts[2+steps], arcs[1][:2]), R, "接点半径")
    require(0 < area(pts) <= exact+1e-7, "拱面积")
    return pts, arcs, exact


def ring(section, steps):
    x, y, floor, span, wall, rise = section
    pts, _, _ = arch(span, wall, rise, steps)
    return [(x, y+u, floor+v) for u, v in pts]


def intersect(polygon, clip):
    """Convex cross-section intersection by half-plane clipping in local YZ."""
    for a, b in zip(clip, clip[1:]+clip[:1]):
        if not polygon:
            return []
        def side(p):
            return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
        out = []
        for p, q in zip(polygon, polygon[1:]+polygon[:1]):
            sp, sq = side(p), side(q)
            if (sp >= 0) != (sq >= 0):
                t = sp/(sp-sq)
                out.append(tuple(v+t*(w-v) for v, w in zip(p, q)))
            if sq >= 0:
                out.append(q)
        polygon = out
    return polygon


def sections(lab, c):
    span, wall, rise, ns = [c[k] for k in ("span_m", "wall_m", "rise_m", "arc_steps")]
    poly, arcs, exact = arch(span, wall, rise, ns)
    design = [(0, u, v) for u, v in poly]
    centers = [(0, x, z) for x, z, *_ in arcs]
    radii = [[centers[i], design[2+j*ns]] for i in range(3) for j in (i, i+1)]
    lab.dxf("59_arch.dxf", [line("ARCH", design, True)]+[point("CENTER", p) for p in centers]
            +[line("RADIUS", r) for r in radii])
    lab.table("59_arcs.csv", "圆心Y_m 圆心Z_m 半径_m 起角_rad 止角_rad", arcs)
    lab.put("59_arch.svg", project("三心拱断面  /  Y–Z", f"跨度 {span:g} m　直墙 {wall:g} m　拱高 {rise:g} m　"
            f"圆弧面积 {exact:.4f} m²　折线面积 {area(poly):.4f} m²",
            [("#188478", design, 3, True)]+[("#df8729", r, 1.5, False) for r in radii], "yz"))
    lab.add(59, "按跨度、直墙和拱高构造内切三圆弧，保留圆心及两处接点",
            "59_arch.svg 59_arch.dxf 59_arcs.csv",
            f"边圆半径 {arcs[0][2]:.4f} m，顶圆 {arcs[1][2]:.4f} m，内切成立，弦化少计 {exact-area(poly):.5f} m²。",
            "边圆半径假定为拱高的 60%，DXF 保存折线。原生拱型参数须另核。")

    def validate_x(xs):
        require(all(b-a >= .01 for a, b in zip(xs, xs[1:])), "测站 X 未严格递增或间距小于 0.01 m")

    def coords(row, n):
        for v in seq(row, n, n, "坐标记录"):
            num(v, -1e5, 1e5, "测量值")

    survey, params1, generated4, waist0, marks = [], [], [], [], []
    for rec in seq(c["offsets"], 2, 20, "offsets"):
        coords(rec, 7)
        x, y, z, left, right, down, up = rec
        require(min(left, right, down, up) > 0, "左右支距与顶底距离须为正")
        cy, base, h = y+(left-right)/2, z-down, down+up
        params1.append((x, cy, base, left+right, h-rise, rise))
        survey.append([*rec, cy, base, left+right, h])
        waist0.append([x, y+left, y-right, base+c["waist_height_m"]])
        generated4.append([[x, y+left, base+h-rise], [x, y-right, base+h-rise],
                           [x, cy, base+h], [x, cy, base]])
        marks += [point("TRAVERSE", (x, y, z)), line("OFFSETS", [(x, y-right, z), (x, y+left, z)]),
                  line("VERTICAL", [(x, cy, base), (x, cy, base+h)])]
        near(cy-(left+right)/2, y-right, "右帮反算")
        near(cy+(left+right)/2, y+left, "左帮反算")
    validate_x([r[0] for r in params1])
    lab.table("60_offsets.csv", "X Y Z 左_m 右_m 下_m 上_m 中Y 底Z 宽_m 高_m", survey)
    lab.dxf("60_marks.dxf", marks)
    lab.add(60, "从导线站和左右支距、顶底记录反算断面中心与底板", "60_offsets.csv 60_marks.dxf",
            f"{len(survey)} 站按 +X 排序，首站底板 {survey[0][8]:g} m，按中心及半宽回推左右帮一致。",
            UNDER+"上距指拱顶与导线点的高差，顶底点位于断面中心线上。")

    def loft(name, p, extra):
        rings = [ring(r, ns) for r in p]
        triangles, volume = sweep(rings)
        lab.dxf(name+".dxf", extra+[line("SECTION", r, True) for r in rings]
                +[face("SHELL", *tri) for tri in triangles])
        return rings, volume, len(triangles)
    survey_rings, measured, n = loft("61_sweep", params1, [line("FLOOR", [r[:3] for r in params1])])
    lab.put("61_sweep.svg", project("支距断面连接  /  轴测示意", "青色为拟合断面，橙色为拱顶和墙脚的同名点连线。",
            [("#22867d", r, 1.5, True) for r in survey_rings]+
            [("#d98931", [r[i] for r in survey_rings], 2, False) for i in (0, 1, 2+ns+ns//2)]))
    lab.add(61, "按同名点逐站连接支距断面并封端", "61_sweep.svg 61_sweep.dxf 60_offsets.csv",
            f"{n} 面，每条边有且仅有两个反向使用，封闭网格有向体积 {measured:.4f} m³。", UNDER)

    groups = generated4 if c["four_points"] is None else seq(c["four_points"], 2, 20, "four_points")
    records, controls, params2 = [], [], []
    for j, group in enumerate(groups, 1):
        for kind, p in zip(("LEFT", "RIGHT", "TOP", "BASE"), seq(group, 4, 4, "四点组")):
            coords(p, 3)
            controls.append(point(kind, p))
            records.append([j, kind, *p])
        a, b, crown, foot = group
        x, y, z = foot
        for p in group:
            near(p[0], x, "四点组不共站")
        near(a[2], b[2], "拱脚不同高")
        near((a[1]+b[1])/2, y, "底板中心")
        near(crown[1], y, "拱顶中心")
        params2.append((x, y, z, a[1]-b[1], a[2]-z, crown[2]-a[2]))
    validate_x([r[0] for r in params2])
    fit, volume, _ = loft("62_four", params2, controls)
    residual = max(min(math.dist(p, q) for q in r) if i < 3 else
                   math.dist(p, tuple((a+b)/2 for a, b in zip(r[0], r[1])))
                   for r, group in zip(fit, groups) for i, p in enumerate(group))
    require(residual < 1e-6, "四点拟合残差超限")
    lab.table("62_groups.csv", "测站 点位 X Y Z", records)
    lab.add(62, "按左拱脚、右拱脚、拱顶、底板四点一组拟合并连接断面", "62_groups.csv 62_four.dxf",
            f"{len(groups)} 组控制点最大残差 {residual:.2g} m，网格体积 {volume:.4f} m³。",
            UNDER+"默认四点由支距样例派生，仅适用于等高拱脚、顶底居中的断面。")

    rows = waist0 if c["waist"] is None else seq(c["waist"], 2, 20, "waist")
    params3, lefts, rights = [], [], []
    require(c["waist_height_m"] <= wall, "腰线高于直墙")
    for rec in rows:
        coords(rec, 4)
        x, yl, yr, z = rec
        require(yl > yr, "腰线左右颠倒")
        lefts.append((x, yl, z))
        rights.append((x, yr, z))
        params3.append((x, (yl+yr)/2, z-c["waist_height_m"], yl-yr, wall, rise))
    validate_x([p[0] for p in params3])
    waist_rings, volume, _ = loft("63_waist", params3, [line("LEFT", lefts), line("RIGHT", rights)])
    for rec, r in zip(rows, waist_rings):
        near(r[0][2]+c["waist_height_m"], rec[3], "腰线标高")
        near(r[1][1]-r[0][1], rec[1]-rec[2], "腰线宽度")
    lab.table("63_waist.csv", "图上X 左Y 右Y 腰线标高_m 腰高_m 底板标高_m",
              [[*row, c["waist_height_m"], p[2]] for row, p in zip(rows, params3)])
    lab.add(63, "从平面双帮线和每站腰线标高恢复巷道", "63_waist.csv 63_waist.dxf",
            f"{len(rows)} 站腰线标高、净宽回代相符，拟合网格体积 {volume:.4f} m³。",
            UNDER+"需输入已提取且同站配对的二维坐标与高程，不识别图纸注记。")

    reference = [(x, y, z-down, span, wall, rise) for x, y, z, _, _, down, _ in c["offsets"]]
    ref, nominal, _ = loft("64_design", reference, [])
    near(nominal, area(poly)*(reference[-1][0]-reference[0][0]), "设计断面棱柱")
    checks, shown = [], []
    for measured_ring, design_ring in zip(survey_rings, ref):
        p, q = [[v[1:] for v in r] for r in (measured_ring, design_ring)]
        a, b = area(p), area(q)
        same = area(intersect(p, q))
        near(same, area(intersect(q, p)), "对调裁剪")
        require(-1e-7 <= same <= min(a, b)+1e-7, "交叠面积")
        checks.append([design_ring[0][0], a, b, same, max(a-same, 0), max(b-same, 0)])
        shown.extend([line("MODEL", measured_ring, True), line("DESIGN", design_ring, True)])
    lab.dxf("64_compare.dxf", shown)
    lab.table("64_compare.csv", "测站X_m 支距模型_m2 设计_m2 交集_m2 模型独有_m2 设计独有_m2", checks)
    worst = max(range(len(checks)), key=lambda j: sum(checks[j][4:]))
    lab.put("64_compare.svg", project("同站断面对照  /  Y–Z", f"X = {checks[worst][0]:g} m　橙色为支距拟合，蓝色为设计。"
               "选取两侧差异面积之和最大的一站。", [("#24749b", ref[worst], 3, True),
               ("#dd8331", survey_rings[worst], 2, True)], "yz"))
    lab.add(64, "比较同桩号设计与支距模型，分别量取两侧差异面积",
            "64_compare.svg 64_compare.csv 64_design.dxf 64_compare.dxf 61_sweep.dxf",
            f"设计网格 {nominal:.4f} m³ 与柱体复算相符，各站交换裁剪顺序后交集面积一致。",
            UNDER+"这里比较截面，未计算三维差集或判定工程超欠挖。")


def ramps(lab, c):
    R, leg, turns = c["radius_m"], c["leg_m"], c["turns"]
    g, w, height = c["grade_pct"]/100, c["span_m"]/2, c["wall_m"]+c["rise_m"]
    count = 48

    def build(v, name, stations, exact, requirement):
        rings, planline, rows, s = [], [], [], 0.
        for i, (x, y, heading) in enumerate(stations):
            if i:
                s += math.dist((x, y), planline[-1][:2])
            z = c["top_m"]-s*g
            planline.append((x, y, z))
            rings.append([(x-u*math.sin(heading), y+u*math.cos(heading), z+dz)
                          for u, dz in ((-w, 0), (w, 0), (w, height), (-w, height))])
            rows.append([i, s, x, y, z, math.degrees(heading)])
        triangles, volume = sweep(rings)
        edges = [[r[j] for r in rings] for j in (0, 1)]
        for a, b in zip(planline, planline[1:]):
            near((a[2]-b[2])/math.dist(a[:2], b[:2]), g, "逐段纵坡")
        require(0 <= exact-s <= exact*.001, "离散误差过大")
        lab.table(f"{v}_axis.csv", "点号 平距累计_m X Y 路面Z 切向角_deg", rows)
        lab.dxf(f"{v}_ramp.dxf", [line("AXIS", planline)]+[line("EDGE", r) for r in edges]
                +[face("SHELL", *t) for t in triangles])
        lab.put(f"{v}_ramp.svg", project(name+"  /  轴测示意",
                f"橙色为路面中线，青色为两侧边线。平距 {s:.2f} m　高差 {s*g:.2f} m",
                [("#137c78", r, 1.6, False) for r in edges]+[("#da7a23", planline, 2, False)]
                +[("#577184", r, 1, True) for r in rings[::6]]))
        lab.add(v, name+"中线、边线及矩形断面扫掠",
                f"{v}_ramp.svg {v}_axis.csv {v}_ramp.dxf",
                f"{requirement}全段坡度复算一致，弦长与解析平距相差 {exact-s:.4f} m，封闭网格 {volume:.3f} m³。",
                DEMO+"每圈按 48 弦离散，标高按弦长推算。")

    stations = []
    pitch = count*2*R*math.sin(math.pi/count)*g
    require(pitch > height, "螺旋一圈的中心线高差不大于断面高")
    for i in range(turns*count+1):
        a = 2*math.pi*i/count
        stations.append((R*math.cos(a), R*math.sin(a), a+math.pi/2))
    near(math.dist(stations[0][:2], stations[-1][:2]), 0, "螺旋端点投影")
    build(65, "螺旋式斜坡道", stations, 2*math.pi*R*turns,
          f"逆时针下降 {turns} 圈，每圈降 {pitch:.3f} m。")
    stations = [(0, 0, 0), (leg, 0, 0)]
    for i in range(1, count//2+1):
        a = 2*math.pi*i/count
        stations.append((leg+R*math.sin(a), R*(1-math.cos(a)), a))
    stations.append((0, 2*R, math.pi))
    for i in range(1, count//2+1):
        a = 2*math.pi*i/count
        stations.append((-R*math.sin(a), R*(3-math.cos(a)), math.pi-a))
    stations.append((leg, 4*R, 0))
    near(stations[-2][1], 4*R, "折返端")
    build(66, "折返式斜坡道", stations, 3*leg+2*math.pi*R, "三段直线、两个相反半圆。")


def box(x, y, z, w, length, height):
    sections = [[(p, y, z), (p, y+length, z), (p, y+length, z+height), (p, y, z+height)] for p in (x, x+w)]
    tris, vol = sweep(sections)
    near(vol, w*length*height, "棱柱体积")
    return tris, vol, sections


def production_chart(summary):
    count = len(summary)
    step = 760/count
    body = []
    for top, start, output, col, label, unit in (
            (115, 1, 2, "#23658b", "掘进", "m"), (316, 4, 5, "#108276", "回采", "t")):
        peak = max(row[output] for row in summary)
        initial = summary[0][start]
        body.append(f'<text x="36" y="{top-7}" font-size="17" font-weight="bold">{label}</text>'
                    f'<text x="112" y="{top-7}" font-size="14">单期最高 {peak:,.2f} {unit}　'
                    f'期初总量 {initial:,.2f} {unit}</text>')
        linepts = [f"112,{top}"]
        for j, row in enumerate(summary):
            x = 112+j*step
            bar = row[output]/peak*120
            y = top+120*(1-row[output+1]/initial)
            linepts.append(f"{x+step},{y}")
            body.append(f'<rect x="{x+step*.10}" y="{top+120-bar}" width="{step*.8}" '
                        f'height="{bar}" fill="{col}" rx="{min(3, step*.1)}">'
                        f'<title>第 {j+1} 期 · {label} {row[output]:g} {unit} · 余 {row[output+1]:g} {unit}</title></rect>')
            if count <= 14:
                body.append(f'<text x="{x+step*.5}" y="{top+137}" font-size="12" '
                            f'text-anchor="middle">{row[output]:,.1f}</text>')
            if j % math.ceil(count/14) == 0:
                body.append(f'<text x="{x+step*.5}" y="{top+155}" text-anchor="middle" '
                            f'font-size="13">第{j+1}期</text>')
        body.append(f'<path d="M112,{top} v120 h760" stroke="#58758a" fill="none"/>'
                    f'<polyline points="{" ".join(linepts)}" stroke="#df8329" stroke-width="3" fill="none"/>'
                    f'<text x="879" y="{top+6}" font-size="13">100%</text>'
                    f'<text x="879" y="{top+120}" font-size="13">0%</text>')
    return svg("地下采掘计划  /  分期进度",
               f"共 {count} 期　柱高按各自单期最高值缩放，橙线表示期末余量占期初总量的比例。", "".join(body), 520)


def workings(lab, c):
    levels, spacing, rooms, pillar = [c[k] for k in ("levels", "interval_m", "rooms", "pillar_m")]
    density, top, rw, length, height = c["ore_t_m3"], c["top_m"], 8., 20., 6.
    num(c["development_m"], 5, 5000, "development_m")
    num(c["stopes_per_period"], 1, 50, "stopes_per_period")
    require(type(c["stopes_per_period"]) is int, "stopes_per_period 须为整数")
    require(height < spacing <= 100 and pillar <= 30, "水平间距应大于采房高且不超过 100，柱宽不超过 30")
    # A directed tree from the collar, with identifiable dependencies.
    links, objects, paths, ore, solids, frames, pillars = [], [], [], [], [], [], []
    reached = {(0, 0, top)}

    def edge(name, kind, p, q, dep):
        require(p in reached and q not in reached, "井巷断开或端点重复")
        reached.add(q)
        links.append((name, dep, p, q, math.dist(p, q)))
        objects.append(line(kind, [p, q]))
        paths.append(({"SHAFT": "#d37d21", "HAUL": "#146581", "XCUT": "#198778"}[kind],
                      [p, q], 3 if kind != "XCUT" else 2, False))

    def prism(tag, x, z, w):
        tris, vol, faces = box(x, 10, z, w, length, height)
        solids.extend(face(tag, *tri) for tri in tris)
        col = "#b0804e" if tag.startswith("PILLAR") else "#0f8077"
        frames.extend((col, ps, 1, True) for ps in faces)
        frames.extend((col, [faces[0][i], faces[1][i]], 1, False) for i in range(4))
        return vol

    for i in range(1, levels+1):
        edge(f"S{i}", "SHAFT", (0, 0, top-spacing*(i-1)), (0, 0, top-spacing*i), f"S{i-1}" if i > 1 else "")
    for i in range(1, levels+1):
        z = top-spacing*i
        prev = (0, 0, z)
        for j in range(1, rooms+1):
            x = 12+(rw+pillar)*(j-1)
            a, b = (x, 0, z), (x, 10, z)
            edge(f"H{i}_{j}", "HAUL", prev, a, f"H{i}_{j-1}" if j > 1 else f"S{i}")
            prev = a
            edge(f"X{i}_{j}", "XCUT", a, b, f"H{i}_{j}")
            name = f"R{i}_{j}"
            volume = prism(name, x-rw/2, z, rw)
            ore.append([name, f"X{i}_{j}", x, z, volume, volume*density])
            if j < rooms:
                pillars.append(prism(f"PILLAR{i}_{j}", x+rw/2, z, pillar))
    total = sum(p[-1] for p in links)
    expected = levels*(spacing+12+(rooms-1)*(rw+pillar)+10*rooms)
    near(total, expected, "井巷总长")
    lab.dxf("67_network.dxf", objects)
    lab.table("67_network.csv", "工程 前置 X1 Y1 Z1 X2 Y2 Z2 长度_m",
              [[name, dep, *p, *q, d] for name, dep, p, q, d in links])
    lab.put("67_network.svg", project("阶段运输布置  /  轴测示意", "橙色为井筒，蓝色为阶段运输巷，青色为穿脉支线。", paths))
    lab.add(67, "按水平分段连接井筒、运输巷及穿脉支线", "67_network.svg 67_network.dxf 67_network.csv",
            f"{levels} 个水平，{len(reached)} 个节点均可从井口到达，全长 {total:.3f} m 与分项复算相符。",
            DEMO+"只画中线，未生成交岔口实体。")
    rock = sum(pillars)
    allore = sum(r[4] for r in ore)
    near(rock+allore, levels*(rw*rooms+(rooms-1)*pillar)*length*height, "采房矿柱总体积")
    lab.dxf("68_rooms.dxf", objects+solids)
    lab.put("68_rooms.svg", project("房柱布置  /  轴测示意", "绿色为采房，棕色为保留间柱。盒体与支线相接，各水平独立计量。", frames+paths, 600))
    lab.table("68_rooms.csv", "采房 前置 中心X 起底Z 体积_m3 吨位_t", ore)
    lab.add(68, "建立分水平采房与保留矿柱，叠加运输系统示意", "68_rooms.svg 68_rooms.dxf 68_rooms.csv",
            f"{len(ore)} 个采房共 {allore:g} m³，间柱 {rock:g} m³，合计与外包长方体逐水平相符。",
            DEMO+"各盒体独立封闭，未作布尔合并，间柱只表示留设体积。")

    # Split advances at the exact period capacity. A parent segment may finish
    # early in the same period. Stoping must wait until at least the next period.
    cap, finish, dev = c["development_m"], {}, []
    used = 0.
    period = 1
    for name, dep, p, q, d in links:
        require(not dep or dep in finish, "掘进工程次序")
        start = 0.
        while d-start > 1e-8:
            if cap-used < 1e-8:
                period, used = period+1, 0.
            advance = min(cap-used, d-start)
            dev.append([period, name, dep, start, start+advance, advance])
            used += advance
            start += advance
        finish[name] = period
    pending, stope, summary = list(ore), [], []
    k, remain_m, remain_t = 0, total, allore*density
    by_period = Counter()
    for row in dev:
        by_period[row[0]] += row[-1]
    while pending or k < period:
        k += 1
        advance = by_period[k]
        require(advance <= cap+1e-7, "当期掘进超限")
        chosen = [r for r in pending if finish[r[1]] < k][:c["stopes_per_period"]]
        for row in chosen:
            pending.remove(row)
            stope.append([k, row[0], row[1], finish[row[1]], row[4], row[5]])
        extracted = sum(r[5] for r in chosen)
        summary.append([k, remain_m, advance, max(0, remain_m-advance), remain_t, extracted,
                        max(0, remain_t-extracted), " ".join(r[0] for r in chosen)])
        remain_m -= advance
        remain_t -= extracted
    near(total, sum(row[2] for row in summary), "掘进长度结转")
    near(allore*density, sum(row[5] for row in summary), "回采吨位结转")
    require(len(set(r[1] for r in stope)) == len(ore) and all(r[0] > r[3] for r in stope), "回采重复或提前")
    lab.table("P45_stoping.csv", "回采期 采房 准备工程 完工期 回采_m3 回采_t", stope)
    lab.table("P46_development.csv", "期 工程 前置 起里程_m 止里程_m 进尺_m", dev)
    lab.table("P46_balance.csv", "期 初余_m 掘进_m 末余_m 初余_t 回采_t 末余_t 采房", summary)
    lab.put("P46_progress.svg", production_chart(summary))
    lab.add(145, "分期回采已完成准备的采房，单列前置工程完工期", "P45_stoping.csv 68_rooms.csv P46_balance.csv 68_rooms.dxf P46_progress.svg",
            f"{len(stope)} 个采房各回采一次，均晚于穿脉完工期，累计 {allore*density:g} t，间柱未计入。",
            "整房一次回采，按期限制采房个数。未考虑损失、贫化、充填或相邻采房作业约束。")
    lab.add(146, "联排掘进与回采，按期拆分工程里程，结转剩余量",
            "P46_progress.svg P46_balance.csv P46_development.csv P45_stoping.csv 67_network.csv",
            f"共 {k} 期，复核进尺 {total:g} m 与可采 {allore*density:g} t，两项余量均归零。",
            "单队按表序接续掘进，同期内先完成前置段。只核里程与吨位，不代表可实施的地下生产计划。")


def run(out, config=None):
    """Create a new directory, returning evidence by course number."""
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    c = params(config)
    lab = Lab()
    lab.put("parameters.json", json.dumps(c, ensure_ascii=False, indent=2, allow_nan=False)+"\n")
    plan(lab, c)
    routes(lab, c)
    short(lab, c)
    sections(lab, c)
    ramps(lab, c)
    workings(lab, c)
    require(set(lab.index) == set(range(49, 69)) | {78, 79, 80, 145, 146}, "课程缺漏")
    lab.put("说明.txt", "教学合成数据。DXF R12 以 1 单位 = 1 m 解释，Z 向上，各题独立局部坐标。\n"
            "未调用 3DMine。请先检查 CAD 导入单位及图层。示意参数不能作为实际设计依据。\n"
            "54_play.html 为离线动画，停用脚本时仍可查看各期图。CSV 使用带 BOM 的 UTF-8。\n"
            "parameters.json 记录本轮输入。145、146 分别对应补充课程 P45、P46。\n")
    out.mkdir(parents=True, exist_ok=False)
    for name, data in lab.files.items():
        with (out/name).open("x", encoding="utf-8", newline="") as f:
            f.write(data)
    return dict(sorted(lab.index.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    try:
        cfg = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else None
        if args.config:
            require(isinstance(cfg, dict), "参数文件顶层须为 JSON 对象")
        results = run(args.out, cfg)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for v, info in results.items():
        print(f"{v:03}  {info['check']}")
