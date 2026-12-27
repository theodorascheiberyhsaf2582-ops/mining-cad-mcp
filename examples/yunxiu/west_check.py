"""Independent cross-check of the bundled Yunxiu west teaching case only.

Node-pressure Newton solve, starting from zero pressure with no flow answers.
It neither opens nor writes VSM files. No licensed simulator result is inferred.
"""
from pathlib import Path
import json
import math
import sys

WEST = "730f7b22aaa1206b24b85b3c12a4d67172fefa1fe4c026a5bc4da6840883e25b"


def linear_system(matrix, rhs):
    """Sparse symmetric elimination. Grounding one node gives a positive definite matrix."""
    n = len(rhs)
    for k, row in enumerate(matrix):
        pivot = row[k]
        if not (pivot > 0 and math.isfinite(pivot)):
            raise ValueError("Invalid grounded conductance matrix")
        right = [(i, x) for i, x in row.items() if i > k]
        for i, x in right:
            ratio = x / pivot
            rhs[i] -= ratio * rhs[k]
            other = matrix[i]
            for j, y in right:
                if j >= i:
                    other[j] = other.get(j, 0.0) - ratio * y
    for k in range(n - 1, -1, -1):
        row = matrix[k]
        rhs[k] = (rhs[k] - math.fsum(y * rhs[j] for j, y in row.items() if j > k)) / row[k]
    return rhs


def nodal(spec):
    coords = {s["id"]: tuple(s[k] for k in "xyz") for s in spec["nodes"]}
    order = sorted(set(coords) - {"ATM"}) + ["ATM"]
    pos = {key: i for i, key in enumerate(order)}
    n = len(order) - 1
    links = []
    for row in spec["airways"]:
        a, b = row["from"], row["to"]
        w, h = row["width"], row["height"]
        length = math.dist(coords[a], coords[b])
        r = row["k"] * (2 * w + 2 * h) * length / (w * h) ** 3
        fixed = row.get("fixed_flow_m3s")
        if "control" in row:
            item = row["control"]
            if fixed is not None:
                raise ValueError("Unexpected control on a fixed driver")
            # Independent nodal formulation on the validated teaching specification.
            if item["kind"] == "stopping" and item["state"] == "sealed":
                fixed = 0.0
            else:
                r += item["resistance_ns2_m8"]
        links.append((row["id"], pos[a], pos[b], r, fixed))

    def equations(p, eps, derivatives=False):
        net = [0.0 for _ in order]
        upper = [{i: 0.0} for i in range(n)] if derivatives else []
        values = {}
        power = []
        for number, a, b, resistance, fixed in links:
            d = p[a] - p[b]
            if fixed is None:
                t = math.hypot(d, eps)
                scale = 1 / math.sqrt(resistance * t)
                q = d * scale
                power.append(abs(d - resistance * q * abs(q)))
                if derivatives:
                    g = scale * (1 - 0.5 * (d / t) ** 2)
                    i, j = min(a, b), max(a, b)
                    upper[i][i] += g
                    if j < n:
                        upper[j][j] += g
                        upper[i][j] = upper[i].get(j, 0.0) - g
            else:
                q = float(fixed)
            net[a] += q
            net[b] -= q
            values[number] = q
        return net, upper, values, max(power)

    p = [0.0 for _ in order]
    steps = 0
    for eps in (1e-3, 1e-5, 1e-7, 1e-10, 1e-13, 1e-16):
        for _ in range(80):
            net, upper, values, loss = equations(p, eps, True)
            norm = math.hypot(*net)
            if norm < 1e-8:
                break
            move = linear_system(upper, net[:-1]) + [0.0]
            for backtrack in range(36):
                candidate = [u - math.ldexp(v, -backtrack) for u, v in zip(p, move)]
                if math.hypot(*equations(candidate, eps)[0]) < norm:
                    p = candidate
                    break
            else:
                raise ArithmeticError(f"Node residual stalled at {norm:.5g}")
            steps += 1
        else:
            raise ArithmeticError("No finite nodal solution")
    return values, dict(iterations=steps, node_error_m3s=max(map(abs, net)), pressure_error_pa=loss)


def check():
    scripts = Path(__file__).resolve().parents[2] / "skills/3dmine-control/scripts"
    sys.path.insert(0, str(scripts))
    import sync_model as model
    base = model.training("yunxiu_air")
    spec = model.patch(base, base["spec"], {"node:T21": [-231, 40, 841.635],
                       "node:J2": [-187, 40, 842.295], "edge:88:width": 5.6})
    if model.digest(spec) != WEST:
        raise ValueError("Wrong west training inputs")
    nodal_q, stats = nodal(spec)
    cycles = model.L.mod("vent_bridge")._script("solve-network").solve(spec)
    cycle_q = {r["id"]: r["flow_m3s"] for r in cycles["airways"]}
    if set(nodal_q) != set(cycle_q) or len(nodal_q) != 199:
        raise ValueError("Missing or extra west branches")
    delta = {i: abs(q - nodal_q[i]) for i, q in cycle_q.items()}
    worst = max(delta, key=delta.get)
    if not (delta[worst] <= 1e-4 and stats["node_error_m3s"] <= 1e-7 and
            stats["pressure_error_pa"] <= 1e-8 and nodal_q[239] == 94 and nodal_q[88] < 0):
        raise ValueError(f"Independent checks disagree at V{worst:03d}: {delta[worst]:.9g}")
    return dict(case="yunxiu_west", teaching=True, spec_sha256=WEST, branches=len(nodal_q),
                native_solver_verified=False, native_save_verified=False, native_reopen_verified=False,
                max_delta_m3s=delta[worst], worst_id=worst, v088_cycle=cycle_q[88],
                v088_nodal=nodal_q[88], nodal=stats,
                cycle_node_error_m3s=cycles["max_flow_residual_m3s"],
                cycle_pressure_error_pa=cycles["max_passive_cycle_residual_pa"])


if __name__ == "__main__":
    result = check()
    if sys.argv[1:] == ["--summary"]:
        print("云岫西翼  ·  调坡加宽固定教学算例\n")
        print(f"对照 {result['branches']} 条风路，按 T21 → J2 为正向。")
        print(f"V088 环路法       {result['v088_cycle']:+.9f} m³/s")
        print(f"V088 节点压力法   {result['v088_nodal']:+.9f} m³/s")
        print(f"最大绝对差        {result['max_delta_m3s']:.4g} m³/s  (V{result['worst_id']:03d})")
        print(f"算例摘要          {WEST}")
        print("\n独立复核通过。负号表示从 J2 流向 T21。")
        print("未读写工作会话或 VSM。Ventsim 原生 F5、另存与重开需要单独验证。")
    else:
        print(json.dumps(result, indent=2, allow_nan=False))
