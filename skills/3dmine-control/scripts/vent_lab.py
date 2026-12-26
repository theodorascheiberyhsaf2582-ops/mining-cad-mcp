"""P47 synthetic teaching network. Pure standard library, no native solver."""
from pathlib import Path
import argparse
import csv
import math

XYZ = {"S": (0, 100, 0), "A": (100, 100, 0), "B": (180, 160, 0),
       "C": (180, 40, 0), "D": (260, 100, 0), "T": (360, 100, 0)}
EDGES = ("SA", "AB", "AC", "BC", "BD", "CD", "DT")
REF = (9, 5, 4, 1, 4, 5, 9)
# Synthetic imposed endpoint pressure difference and BC throttling loss, Pa.
HEAD = 4.38
BC_EXTRA = 0.116
EPS = 1e-8


def table(path, fields, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields.split())
        for row in rows:
            writer.writerow([format(v, ".12g") if isinstance(v, float) else v for v in row])


def write_dxf(path):
    # R12 ASCII, model coordinates are in metres. No shared terminal vertices
    # within an entity. Shared endpoints of distinct entities are coincident.
    records = []
    def add(*pairs):
        records.extend(str(value) for value in pairs)
    add(0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009",
        9, "$EXTMIN", 10, 0, 20, 40, 30, 0,
        9, "$EXTMAX", 10, 360, 20, 160, 30, 0, 0, "ENDSEC")
    add(0, "SECTION", 2, "TABLES", 0, "TABLE", 2, "LTYPE", 70, 1,
        0, "LTYPE", 2, "CONTINUOUS", 70, 0, 3, "Solid", 72, 65,
        73, 0, 40, 0.0, 0, "ENDTAB", 0, "TABLE", 2, "LAYER", 70, 8)
    for name, colour in zip(("0",) + EDGES, (7, 3, 7, 4, 2, 4, 7, 1)):
        add(0, "LAYER", 2, name, 70, 0, 62, colour, 6, "CONTINUOUS")
    add(0, "ENDTAB", 0, "ENDSEC", 0, "SECTION", 2, "BLOCKS", 0,
        "ENDSEC", 0, "SECTION", 2, "ENTITIES")
    for name in EDGES:
        add(0, "POLYLINE", 8, name, 66, 1, 10, 0, 20, 0, 30, 0, 70, 8)
        for node in name:
            x, y, z = XYZ[node]
            add(0, "VERTEX", 8, name, 10, x, 20, y, 30, z, 70, 32)
        add(0, "SEQEND", 8, name)
    add(0, "ENDSEC", 0, "EOF")
    path.write_bytes(("\r\n".join(records) + "\r\n").encode("ascii"))


def branch(name):
    a, b = name
    position = {"SA": "进风巷道", "DT": "出风巷道"}.get(name, "内部巷道")
    kind = "定流巷道" if name == "BC" else "普通巷道"
    q_set = 1 if name == "BC" else ""
    alpha = 0.0032 if name in ("AC", "BD") else 0.0016
    area, perimeter, natural, equivalent = 4, 8, 0, 0
    length = math.dist(XYZ[a], XYZ[b])
    resistance = alpha * perimeter * (length + equivalent) / area**3
    return (name, a, b, position, kind, alpha, area, perimeter,
            natural, equivalent, q_set, length, resistance)


def evaluate(q):
    if len(q) != 7 or any(not math.isfinite(x) or abs(x) > 1000 for x in q):
        raise ValueError("仅接受七个有限数，教学检查范围为 -1000 至 1000")
    inflow = dict.fromkeys(XYZ, 0.0)
    outflow = inflow.copy()
    losses, branches = {}, []
    for name, value in zip(EDGES, q):
        a, b = name
        outflow[a] += value
        inflow[b] += value
        resistance = branch(name)[-1]
        friction = resistance * value * abs(value)
        extra = BC_EXTRA if name == "BC" else 0.0
        losses[name] = friction + extra
        branches.append((name, value, resistance, friction, extra, losses[name]))
    nodes = [(n, *XYZ[n], inflow[n], outflow[n], inflow[n]-outflow[n]) for n in XYZ]
    def path(seq):
        return sum(losses[a+b] for a, b in zip(seq, seq[1:]))
    errors = [("node_" + n, "m3/s", inflow[n]-outflow[n]) for n in "ABCD"]
    errors += [("ends", "m3/s", q[0]-q[-1]), ("BC_fixed", "m3/s", q[3]-1),
               ("ABC_minus_AC", "Pa", path("ABC")-path("AC")),
               ("BCD_minus_BD", "Pa", path("BCD")-path("BD")),
               ("SABDT_minus_head", "Pa", path("SABDT")-HEAD)]
    passed = all(value > 0 for value in q) and all(abs(v) <= EPS for _, _, v in errors)
    return branches, nodes, errors, passed


def generate(out):
    out = Path(out)
    branches, nodes, errors, passed = evaluate(REF)
    if not passed:
        raise ArithmeticError("演算未通过")
    out.mkdir(parents=True, exist_ok=False)
    write_dxf(out / "P47_vent.dxf")
    table(out / "P47_input.csv",
          "edge start end location type alpha_Ns2_m4 area_m2 perimeter_m natural_Pa added_length_m set_Q_m3_s length_m R_Ns2_m8",
          [branch(e) for e in EDGES])
    table(out / "P47_nodes.csv", "node X_m Y_m Z_m in_m3_s out_m3_s in_minus_out_m3_s", nodes)
    table(out / "P47_losses.csv", "edge Q_m3_s R_Ns2_m8 friction_Pa extra_Pa sum_Pa", branches)
    table(out / "P47_checks.csv", "residual unit signed_error", errors)
    (out / "说明.txt").write_text(
        "P47 自编课堂演算，非现场设计、非软件解算结果。详见 references/vent-lab.md。\n"
        "DXF 仅为七条有向多段线，1 单位按 1 m。参照 P47_input.csv 手工设参数，只有 BC 设定流量。\n"
        "P47_nodes.csv 含坐标与参考收支，P47_losses.csv、P47_checks.csv 为独立算术对照。\n"
        "仅对照计算假设 S 至 T 有 4.38 Pa 压差，BC 增加 0.116 Pa 调节损失。均不录入软件。\n"
        "缺风机数据时仅练习到检查网络。不要将对照数当作软件的预测值或实测值。\n",
        encoding="utf-8-sig")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="新建算例目录")
    group.add_argument("--check", type=float, nargs=7, metavar=EDGES, help="按指定方向输入七个风量")
    args = parser.parse_args()
    if args.out:
        print(generate(args.out))
        return 0
    _, _, errors, passed = evaluate(args.check)
    for name, unit, value in errors:
        print(f"{name} = {value:.10g} {unit}")
    print("positive_directions =", all(v > 0 for v in args.check))
    print("reference_case =", passed)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

