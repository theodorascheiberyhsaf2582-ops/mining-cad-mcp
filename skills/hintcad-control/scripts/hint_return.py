"""Read a JDW and a separately returned HintCAD 5.83 JD. Never write a simulated JD."""
import math
from pathlib import Path

import hint_formats as fmt

TOLERANCE_M = 0.001
PARAMETERS = {"radius_m": 4, "entry_m": 1, "exit_m": 8}
LIMIT = 5000


def _read(path, suffix):
    path = Path(path)
    fmt.require(path.suffix.lower() == "."+suffix, "请按 JDW 与 JD 的真实扩展名选择文件")
    data = fmt.parse(suffix, fmt.read_local(path))
    fmt.require(2 <= data["total"] <= LIMIT, "交点应为 2 至 5000 条，请分段复核")
    fmt.require(all(0 < len(r["label"]) <= 80 for r in data["rows"]), "交点名称为空或过长")
    return data


def _xy(point):
    return (point["north_m"], point["east_m"])


def _stations(data):
    rows = data["rows"]
    points = [_xy(r) for r in rows]
    stations = [data["summary"]["start_station_m"]]
    for u, v in zip(points, points[1:]):
        distance = math.dist(u, v)
        fmt.require(distance > 0, "相邻交点重合")
        stations.append(stations[-1]+distance)
    return stations


def controls(path):
    data = _read(path, "jdw")
    rows = data["rows"]
    chain = _stations(data)
    checkpoints = [dict(record=i+1, label=rows[i]["label"], north_m=rows[i]["north_m"],
                        east_m=rows[i]["east_m"], control_station_m=chain[i])
                   for i in sorted({0, 1, len(rows)//2, len(rows)-1})]
    return dict(points=len(rows), axes="N,E", start_station_m=chain[0], control_length_m=chain[-1]-chain[0],
                control_end_m=chain[-1], checkpoints=checkpoints, source_sha256=data["sha256"],
                control_only=all(not r[k] for r in rows for k in PARAMETERS),
                note="控制折线累计平距。未作曲线、断链或竖向设计。")


def compare(source, returned):
    """Compare in record order. Do not match nearest neighbours or automatically swap axes."""
    before, after = _read(source, "jdw"), _read(returned, "jd")
    a, b = before["rows"], after["rows"]
    same_count = len(a) == len(b)
    chain = _stations(before)
    start = after["summary"]["start_station_m"]
    eps = TOLERANCE_M
    start_ok = abs(chain[0]-start) <= eps
    changed, curves, labels, stations = [], [], [], []
    review = []
    maximum = 0.0
    source_is_polyline = all(not r[k] for r in a for k in PARAMETERS)
    returned_is_polyline = all(not r["parameters"][i] for r in b for i in PARAMETERS.values())
    linear = source_is_polyline and returned_is_polyline
    for index, (p, q) in enumerate(zip(a, b), 1):
        delta = math.dist(_xy(p), _xy(q))
        maximum = max(maximum, delta)
        if delta > eps:
            changed.append(dict(record=index, label=p["label"], delta_m=delta,
                                north_delta_m=q["north_m"]-p["north_m"],
                                east_delta_m=q["east_m"]-p["east_m"],
                                axes_may_be_swapped=math.dist(_xy(p), _xy(q)[::-1]) <= eps))
        if p["label"] != q["label"]:
            labels.append(dict(record=index, expected=p["label"], actual=q["label"]))
        differences = {k: [p[k], q["parameters"][i]] for k, i in PARAMETERS.items()
                       if abs(p[k] - q["parameters"][i]) > eps}
        if differences:
            curves.append(dict(record=index, label=p["label"], fields=differences))
        # Never infer curves, virtual intersections or station equations from the three selected values.
        if p["virtual"] or q["codes"][0] or q["codes"][1] not in (0, 1, 2, 10):
            review.append(index)
        if linear and abs(q["chainage_fields"][0]-chain[index-1]) > eps:
            stations.append(dict(record=index, expected_m=chain[index-1], saved_m=q["chainage_fields"][0]))
    locations_ok = same_count and not changed
    control_ok = locations_ok and start_ok and not labels
    fields_ok = same_count and not curves
    ok = control_ok and fields_ok and not review and not stations
    return dict(ok=ok, scope="jdw_jd_selected_fields", native_verified=False, design_verified=False,
                source_sha256=before["sha256"], return_sha256=after["sha256"], tolerance_m=eps,
                total=len(a), returned=len(b), count_matches=same_count, start_matches=start_ok,
                start_station_m=chain[0], returned_start_m=start, coordinate_match=locations_ok,
                control_match=control_ok, max_position_delta_m=maximum,
                coordinate_changes=len(changed), coordinate_details=changed[:12],
                label_changes=len(labels), label_details=labels[:12],
                curve_fields_match=fields_ok, curve_change_count=len(curves), curve_details=curves[:12],
                review_count=len(review), review_records=review[:12],
                polyline_chainage_checked=linear, chainage_changes=len(stations) if linear else None,
                chainage_details=stations[:12], control_end_m=chain[-1], returned_end_m=b[-1]["chainage_fields"][0],
                note="只对照起桩、点号、顺序、北东坐标及半径和两端缓和段字段。全零折线另核对交点桩号。"
                     "曲线或断链桩号、线元、软件操作与工程结论需另行核实。差异每类最多显示 12 条。")
