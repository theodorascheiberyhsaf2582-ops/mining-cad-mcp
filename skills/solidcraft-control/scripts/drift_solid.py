"""Convert one verified 3dmine-drifts/2 segment to a local SolidCraft prism."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

CLI_SHA256 = "351e71ef71d6e279a89c96316fb3907631198b050a1deb1b3ecd83528d1595f5"
ENGINE_SHA256 = "e0909bfc85a7c8f16bf060fdcf2d01525a6b61e4cf5c35402d2cf56e5e0ba98a"
MM_TOL = 0.0001
REL_TOL = 1e-7
LIMITS = [
    "独立单段法截面直棱柱，局部毫米坐标。无斜切接头、岔口、支护或交汇扣重。",
    "三心拱采用原离散弦段。实体体积核对 prism_m3，不替代原井巷拼接毛量或净量。",
    "单体无干涉比较对象，不评价相邻巷道、设备净空、通行或施工条件。",
]


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _num(x, field, limit=1e18):
    _check(type(x) in (int, float) and -limit <= x <= limit, f"{field} 须为范围内有限数")
    return float(x)


def _vector(v, n, field, limit=1e8):
    _check(isinstance(v, (list, tuple)) and len(v) == n, f"{field} 需要 {n} 个坐标")
    return [_num(x, field, limit) for x in v]


def _name(s):
    _check(type(s) is str and re.fullmatch(r"[A-Za-z0-9_\u3400-\u9fff][\u3400-\u9fffA-Za-z0-9_. ()（）-]{0,95}", s)
           and ".." not in s and s == s.rstrip(" ."), "路线或断面编号不符合白名单")
    return s


def _one(rows, key, name, segment=None):
    _check(isinstance(rows, list) and 0 < len(rows) <= 6000, f"{key} 记录缺失或超限")
    matches = []
    for row in rows:
        _check(isinstance(row, dict), f"{key} 记录格式无效")
        if _name(row.get(key)) != name:
            continue
        if segment is not None:
            _check(type(row.get("segment")) is int and row["segment"] > 0, "段号无效")
            if row["segment"] != segment:
                continue
        matches.append(row)
    _check(len(matches) == 1, f"{name} 的 {key} 或段记录缺失或重复")
    return matches[0]


def _same(got, expected, field, tol=1e-8, rel=1e-9):
    _check(math.isclose(_num(got, field, 1e30), expected, abs_tol=tol, rel_tol=rel),
           f"{field} 实际 {got}，预期 {expected}")


def _cross(a, b):
    return [a[i-2] * b[i-1] - a[i-1] * b[i-2] for i in range(3)]


def _profile(points, anchor):
    _check(isinstance(points, list) and 3 <= len(points) <= 128, "断面需要 3～128 个顶点")
    xy = [[round((x - a) * 1000, 9) for x, a in zip(_vector(p, 2, "points"), anchor)]
          for p in points]
    # Every other vertex must lie to the left of every directed edge. This
    # also rules out self-crossing stars with consistent consecutive turns.
    for i, (x, y) in enumerate(xy):
        j = (i + 1) % len(xy)
        dx, dy = xy[j][0] - x, xy[j][1] - y
        d = math.hypot(dx, dy)
        _check(d >= 0.009999 and max(abs(x), abs(y)) < 1e8, "断面含极短边或超出建模范围")
        _check(dy * x - dx * y >= -1e-4 * d, "轴线锚点在断面外")
        for k, (u, v) in enumerate(xy):
            if k not in (i, j):
                _check(dx * (v - y) - dy * (u - x) > 0, "断面须逆时针、严格凸，无复点和自交")
    return xy


def _expected(xy, length):
    pairs = list(zip(xy, xy[1:] + xy[:1]))
    twice = [a[0]*b[1] - a[1]*b[0] for a, b in pairs]
    area = math.fsum(twice) / 2
    _check(area > 0, "断面退化")
    centroid = [math.fsum((a[i]+b[i])*c for (a, b), c in zip(pairs, twice)) / (6*area)
                for i in (0, 1)]
    perimeter = math.fsum(math.dist(a, b) for a, b in pairs)
    return {
        "body_count": 1, "closed": True, "faces": len(xy)+2, "vertices": 2*len(xy),
        "edges": 3*len(xy), "length_mm": length, "normal_area_m2": area / 1e6,
        "volume_mm3": area * length, "volume_m3": area * length / 1e9,
        "area_mm2": 2*area + perimeter*length,
        "center_of_mass": centroid + [length / 2],
        "bbox": {"min": list(map(min, zip(*xy))) + [0.0],
                 "max": list(map(max, zip(*xy))) + [length]},
    }


def _prepare(data, route, segment):
    _name(route)
    _check(type(segment) is int and 1 <= segment <= 3000, "段号必须是从 1 起算的整数")
    _check(isinstance(data, dict) and data.get("schema") == "3dmine-drifts/2"
           and data.get("units") == "m", "只接受以米为单位的 3dmine-drifts/2")
    conditions = data.get("conditions")
    _check(isinstance(conditions, dict) and conditions.get("schema") == "3dmine-drift-conditions/2",
           "缺少 3dmine-drift-conditions/2")
    cond = _one(conditions.get("routes"), "id", route)
    summary = _one(data.get("routes"), "route", route)
    s = _one(data.get("segments"), "route", route, segment)
    pid = _name(cond.get("profile"))
    _check(summary.get("profile") == pid, "路线断面与条件不符")
    profile = _one(data.get("profiles"), "id", pid)
    _check(profile.get("shape") in ("rectangle", "three_center", "polygon"), "不支持的断面类型")
    anchor = _vector(cond.get("anchor"), 2, "anchor")
    xy = _profile(profile.get("points"), anchor)

    start, end = [_vector(s.get(k), 3, k) for k in ("start", "end")]
    u, v = [_vector(s.get(k), 3, k, 1.001) for k in ("u_axis", "v_axis")]
    _same(math.hypot(*u), 1, "U 轴长度")
    _same(math.hypot(*v), 1, "V 轴长度")
    _same(math.fsum(i*j for i, j in zip(u, v)), 0, "断面轴正交性")
    t = _cross(u, v)
    length = _num(s.get("length_m"), "length_m", 1e5)
    _check(length >= 1e-5, "轴线长度小于 0.00001 m")
    _same(math.dist([a + b*length for a, b in zip(start, t)], end), 0, "轴向推算终点", 1e-7)
    lo, hi = [_num(s.get(k), k) for k in ("from_m", "to_m")]
    _check(0 <= lo < hi <= _num(summary.get("length_m"), "路线总长") + 1e-7, "里程超出路线")
    _same(hi-lo, length, "里程差")
    expected = _expected(xy, length*1000)
    for obj, key in ((profile, "mesh_area_m2"), (s, "normal_area_m2"), (summary, "area_m2")):
        _same(obj.get(key), expected["normal_area_m2"], key, 1e-12)
    _same(s.get("prism_m3"), expected["volume_m3"], "prism_m3", 1e-12)
    delta = _num(s.get("miter_delta_m3"), "miter_delta_m3")
    _same(s.get("gross_m3"), expected["volume_m3"] + delta, "gross_m3")
    for k in ("crs", "z_datum"):
        _check(type(data.get(k)) is str and 0 < len(data[k].strip()) <= 512, f"缺少有效 {k}")
    for k in ("design_sha256", "conditions_sha256"):
        _check(type(data.get(k)) is str and re.fullmatch("[0-9a-fA-F]{64}", data[k]), f"{k} 无效")
    _check(conditions.get("design_sha256") == data["design_sha256"], "条件与设计摘要不一致")
    matrix = [[u[i]/1000, v[i]/1000, t[i]/1000, start[i]] for i in range(3)]
    transform = {
        "schema": "drift-solid-transform/1", "route": route, "segment": segment,
        "design_sha256": data["design_sha256"], "conditions_sha256": data["conditions_sha256"],
        "crs": data["crs"], "z_datum": data["z_datum"], "profile": pid, "shape": profile["shape"],
        "anchor_uv_m": anchor, "section_xy_mm": xy, "from_m": lo, "to_m": hi, "length_m": length,
        "start_m": start, "end_m": end, "u_axis": u, "v_axis": v, "t_axis": t,
        "local_mm_to_world_m": matrix + [[0, 0, 0, 1]],
        "convention": "矩阵左乘列向量 [x_mm, y_mm, z_mm, 1]，得到 [东_m, 北_m, 高程_m, 1]。"
                      "局部原点为段起点，XY 为 (断面 UV − 锚点) × 1000，+Z 沿 U × V 至段终点。",
        "source_prism_m3": s["prism_m3"], "source_miter_delta_m3": delta,
        "source_gross_m3": s["gross_m3"], "limitations": LIMITS,
    }
    return transform, expected


def _commands(points, length):
    refs = ["l1.start"] + [f"l{i}.end" for i in range(1, len(points))]
    steps = [
        ("parameters.add", dict(name="DriftLength", value=length, unit="mm")),
        ("sketch.create", dict(plane="XY", name="Section")),
        ("sketch.line", dict(points=points, closed=True, infer=False)),
        ("sketch.constraint.fix", dict(entities=refs)),
        ("sketch.solve", {}),
        ("sketch.finish", {}),
        ("solid.extrude", dict(sketch="Section", name="DriftPrism", distance="DriftLength",
                               body_name="DriftSolid")),
        ("inspect.interference", {}),
        ("inspect.measure", {}),
    ]
    return {"commands": [{"command": c, "params": p} for c, p in steps]}


def _section(points):
    dxf = [0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1015", 9, "$INSUNITS", 70, 4,
           0, "ENDSEC", 0, "SECTION", 2, "ENTITIES", 0, "LWPOLYLINE", 5, "10",
           100, "AcDbEntity", 8, "SECTION_MM", 100, "AcDbPolyline", 90, len(points), 70, 1]
    for x, y in points:
        dxf.extend([10, f"{x:.9f}", 20, f"{y:.9f}"])
    dxf.extend([0, "ENDSEC", 0, "EOF", ""])
    return "\r\n".join(map(str, dxf)).encode("ascii")


def _sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _json(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _new(path, content):
    with path.open("xb") as f:
        f.write(content)


def _engine(cli):
    if cli is None:
        # A sandbox may redirect LOCALAPPDATA away from the user's installation.
        default = Path.home() / "AppData" / "Local"
        relative = Path("Programs") / "SolidCraft" / "solidcraft-cli.exe"
        cli = default / relative
        if not cli.is_file() and os.environ.get("LOCALAPPDATA"):
            cli = Path(os.environ["LOCALAPPDATA"]) / relative
    cli = Path(cli)
    _check(not str(cli).startswith(("\\\\", "//")), "不使用网络 CLI 路径")
    try:
        if os.name != "nt" or not cli.is_file():
            return None, "未找到 Windows SolidCraft CLI"
        cli = cli.resolve(strict=True)
        engine = cli.with_name("solidcraft.exe")
        if cli.name.lower() != "solidcraft-cli.exe" or _sha(cli) != CLI_SHA256:
            return None, "CLI 名称或指纹与核验版不符"
        if not engine.is_file() or _sha(engine) != ENGINE_SHA256:
            return None, "配套 solidcraft.exe 缺失或指纹与核验版不符"
    except OSError:
        return None, "无法读取并核对安装文件"
    return cli, None


def _run(cli, out, *args, script=None):
    result = subprocess.run(
        [str(cli), *args], cwd=out, input=script if script is not None else b"",
        capture_output=True, timeout=120, shell=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"SolidCraft {args[0]} 失败 ({result.returncode}) {detail[:500]}")
    if args == ("--version",):
        _check(result.stdout.strip() == b"solidcraft-cli 0.72.0", "SolidCraft CLI 版本不符")
        return
    return json.loads(result.stdout)


def _measure(report, target, native=False):
    bodies = report.get("bodies", [])
    _check(report.get("body_count") == 1 and len(bodies) == 1, "预期恰好一个实体")
    body = bodies[0]
    _check(body.get("closed") is True and body["kernel"]["shells"] == 1
           and report["total"]["open_bodies_skipped"] == 0 and not body.get("notes"), "实体未闭合或测量有警告")
    _check(body.get("face_types") == {"plane": target["faces"]}, "面类型或数量有误")
    for k in ("faces", "vertices", "edges"):
        _check(body.get(k) == target[k], f"实体拓扑 {k} 不符")
    for k in ("volume_mm3", "area_mm2"):
        _same(body.get(k), target[k], k, 1e-8, REL_TOL)
    for key in ("min", "max", "center_of_mass"):
        actual = body if key == "center_of_mass" else body["bbox"]
        expected = target if key == "center_of_mass" else target["bbox"]
        _same(math.dist(_vector(actual.get(key), 3, key, 1e9), expected[key]), 0, key, MM_TOL)
    _check(not any(f.get("error") or f.get("warning") or f.get("suppressed") or f.get("rolled_back")
                   for f in report.get("timeline", [])), "重读时存在特征失效、警告或抑制")
    measured = {k: body[k] for k in ("closed", "faces", "vertices", "edges", "volume_mm3",
                                     "area_mm2", "bbox", "center_of_mass")}
    measured.update(body_count=1, volume_m3=body["volume_mm3"]/1e9)
    if native:
        _check([f["type"] for f in report["timeline"]] == ["Sketch", "ExtrudeFeature"],
               "重读后缺少草图或拉伸特征")
        sketch, = report["sketches"]
        _check(sketch["dof"] == 0 and sketch["status"] == "solved" and sketch["profiles"] == 1
               and sketch["curves"] == target["faces"] - 2 and sketch["wires_ok"] is True, "草图求解异常")
        param, = [p for p in report["params"] if p["name"] == "DriftLength"]
        _check(param["unit"] == "mm" and not param["error"], "长度参数异常")
        _same(param["value"], target["length_mm"], "DriftLength", MM_TOL, 0)
        measured.update(length_mm=param["value"], sketch_dof=sketch["dof"])
    return measured


def _step_vertices(path, points, length):
    # Restricted to the native 0.72.0 exporter. No external STEP is parsed.
    text = path.read_text(encoding="utf-8")
    _check("SI_UNIT(.MILLI.,.METRE.)" in text, "STEP 单位未核实为毫米")
    coords = dict(re.findall(r"#(\d+)=CARTESIAN_POINT\('',\(([^)]+)\)\);", text))
    refs = re.findall(r"#\d+=VERTEX_POINT\('',#(\d+)\);", text)
    remaining = [[x, y, z] for x, y in points for z in (0.0, length)]
    _check(len(refs) == len(remaining), "STEP 端面顶点数与断面不符")
    for ref in refs:
        p = [float(c) for c in coords[ref].split(",")]
        nearest = min(remaining, key=lambda q: math.dist(p, q))
        _check(math.dist(p, nearest) <= MM_TOL, "STEP 端面顶点位置与原断面不符")
        remaining.remove(nearest)
    return len(refs)


def _model(cli, out, script, points, expected, variant):
    _run(cli, out, "--version")
    options = ("--validation", "each_step", "--fail-on-import-warnings")
    args = ("run", "-", *options, "--param-check", "strict")
    # Check the in-memory result before saving anything. Always send the
    # generated bytes through stdin so no path in the source can be executed.
    results = _run(cli, out, *args, "--results", script=script)
    parameter, sketch, wire, fixed, solved, finish, prism, clash, report = results
    _same(parameter["value"], expected["length_mm"], "DriftLength", MM_TOL, 0)
    _check(sketch["name"] == "Section" and len(wire["created"]["points"]) == len(points)
           and fixed["result"]["changed"] == len(points), "草图顶点或约束数量不符")
    _check(solved["dof"] == 0 and solved["status"] == "solved" and not solved["failing"]
           and solved["profiles"] == finish["profiles"] == 1, "断面须恰好一个闭环且自由度为零")
    _check(prism["created_bodies"] == ["DriftSolid"] and not prism["warning"], "拉伸异常")
    _check(clash["checked"] == 1 and clash["count"] == 0 and not clash["interferences"]
           and not clash["unchecked"] and not clash["truncated"] and not clash["budget_exceeded"]
           and clash["pairs_not_checked"] == clash["pairs_candidate"] == 0, "单体干涉检查结果异常")
    measured = {"build": _measure(report, expected), "sketch_dof": solved["dof"],
                "interference": {"bodies": clash["checked"], "count": clash["count"],
                                 "pairs_candidate": clash["pairs_candidate"],
                                 "applicable": False, "reason": "单个实体，没有可比较的实体对"}}
    sc, step = out / "drift.sc", out / "drift.step"
    _check(not any(os.path.lexists(f) for f in (sc, step)), "拒绝覆盖已有模型")
    exported = _run(cli, out, *args, "--save", sc.name, "--out", step.name, script=script)
    measured["export"] = _measure(exported, expected)
    before = _sha(sc)
    measured["step"] = _measure(_run(cli, out, "eval", step.name, *options), expected)
    measured["step"]["matched_vertices"] = _step_vertices(step, points, expected["length_mm"])
    # --param is applied to a fresh copy. No --save here. Reopen the original
    # last to check that the nominal value still builds and its hash is stable.
    trial = _run(cli, out, "eval", sc.name, *options, "--param", f"DriftLength={variant['length_mm']:.9f}")
    measured["parameter_test"] = _measure(trial, variant, native=True)
    measured["native"] = _measure(_run(cli, out, "eval", sc.name, *options), expected, native=True)
    _check(_sha(sc) == before, "试调参数后原 SC 发生变化")
    return measured


def build(data: dict, route: str, segment: int, out: Path, *, cli: Path | None = None) -> dict:
    """Build only into a new directory. A missing or unknown CLI leaves an unverified plan."""
    transform, expected = _prepare(data, route, segment)
    points, length = transform["section_xy_mm"], expected["length_mm"]
    variant = _expected(points, round(length * (1.05 if length <= 9.5e7 else 0.95), 9))
    script = _json(_commands(points, length))
    cli, reason = _engine(cli)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    out = out.resolve(strict=True)
    files = ["commands.json", "section.dxf", "transform.json"]
    _new(out / files[0], script)
    _new(out / files[1], _section(points))
    _new(out / files[2], _json(transform))
    summary = {
        "schema": "drift-solid/1", "route": route, "segment": segment, "profile": transform["profile"],
        "status": "unverified", "verified": False, "reason": reason, "expected": expected,
        "parameter_test_expected": variant, "measured": None,
        "tolerances": {"position_mm": MM_TOL, "area_volume_relative": REL_TOL},
        "limitations": LIMITS, "source_miter_delta_m3": transform["source_miter_delta_m3"],
        "source_gross_m3": transform["source_gross_m3"],
    }
    if cli is not None:
        summary["cli"] = {"version": "0.72.0", "sha256": CLI_SHA256, "engine_sha256": ENGINE_SHA256}
        try:
            measured = _model(cli, out, script, points, expected, variant)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
            summary.update(status="failed", reason=f"核验失败，目录内模型不可交付。{exc}")
            _new(out / "report.json", _json(summary))
            raise RuntimeError(summary["reason"]) from exc
        files.extend(["drift.sc", "drift.step"])
        summary.update(status="verified", verified=True, measured=measured)
    summary["files"] = {f: _sha(out / f) for f in files}
    _new(out / "report.json", _json(summary))
    summary["files"]["report.json"] = _sha(out / "report.json")
    return summary


def build_many(data: dict, selections: list[tuple[str, int]], out: Path,
               *, cli: Path | None = None) -> dict:
    """Validate all selections first, then build separate prisms in numbered folders."""
    _check(isinstance(selections, list) and 1 <= len(selections) <= 3000, "请选择 1～3000 个独立井巷段")
    seen = set()
    for item in selections:
        _check(isinstance(item, (list, tuple)) and len(item) == 2, "批次项应为 (路线编号, 段号)")
        _prepare(data, *item)
        _check(tuple(item) not in seen, "批次有重复选择")
        seen.add(tuple(item))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    batch = {"schema": "drift-solid-batch/1", "requested": len(selections), "items": [],
             "verified": False, "status": "failed", "limitations": LIMITS}
    for index, (route, segment) in enumerate(selections, 1):
        folder = f"S{index:04d}"
        try:
            result = build(data, route, segment, out / folder, cli=cli)
        except (ValueError, OSError, RuntimeError) as exc:
            batch["failure"] = dict(route=route, segment=segment, folder=folder, reason=str(exc))
            _new(out / "batch.json", _json(batch))
            raise
        batch["items"].append({
            "route": route, "segment": segment, "folder": folder, "status": result["status"],
            "expected_m3": result["expected"]["volume_m3"],
            "step_m3": result["measured"]["step"]["volume_m3"] if result["verified"] else None,
            "report_sha256": result["files"]["report.json"],
        })
    batch["verified"] = all(item["status"] == "verified" for item in batch["items"])
    batch["status"] = "verified" if batch["verified"] else "unverified"
    _new(out / "batch.json", _json(batch))
    return batch


def _load(path):
    def unique(pairs):
        obj = dict(pairs)
        _check(len(obj) == len(pairs), "输入 JSON 存在重复键")
        return obj

    def finite(s):
        value = float(s)
        _check(math.isfinite(value), "输入 JSON 存在非有限数")
        return value

    _check(path.is_file() and path.stat().st_size <= 64*1024**2, "请指定 64 MiB 以内的 drifts.json")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                      parse_float=finite, parse_constant=finite)


def main():
    p = argparse.ArgumentParser(description="从已核实的 drifts.json 生成单段 SolidCraft 局部模型及核验材料")
    p.add_argument("drifts", type=Path)
    p.add_argument("--route")
    p.add_argument("--segment", type=int)
    p.add_argument("--all-segments", action="store_true", help="逐段独立建模，生成 batch.json")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--cli", type=Path, help="指定已核验的本地 SolidCraft 0.72.0 CLI")
    a = p.parse_args()
    try:
        data = _load(a.drifts)
        if a.all_segments:
            _check(a.route is None and a.segment is None, "全量模式不能同时指定路线或段号")
            _check(isinstance(data, dict) and isinstance(data.get("segments"), list)
                   and all(isinstance(s, dict) for s in data["segments"]), "井巷段列表无效")
            selections = [(s.get("route"), s.get("segment")) for s in data["segments"]]
            summary = build_many(data, selections, a.out, cli=a.cli)
        else:
            _check(a.route is not None and a.segment is not None, "请同时指定路线和段号")
            summary = build(data, a.route, a.segment, a.out, cli=a.cli)
    except (ValueError, OSError, RuntimeError) as exc:
        p.exit(1, f"转换失败。{exc}\n")
    print(json.dumps(summary, ensure_ascii=False, allow_nan=False))
    return 0 if summary["verified"] else 2


if __name__ == "__main__":
    sys.exit(main())
