"""Yunxiu is an entirely fictional, metric ENZ teaching model. No survey inputs."""
from __future__ import annotations
from collections import defaultdict, deque
import hashlib
import json
import math
from pathlib import Path

LEVELS = (920, 840, 760, 680, 600)
COLUMNS = (-235, -75, 85, 245, 365)
RADIUS = 110
STEPS = 10
VENT_Q = 94.0
PHYSICAL = "云岫-实体井巷"
AIR = "云岫-通风教学"
CRS = "云岫教学矿局部 ENZ · 米"
Z_DATUM = "教学高程，主广场 1000 m"
INFO = {
    "ramp": ("无轨斜坡道", "#d59b45", 5.8, 5.1, .016),
    "cage": ("副井兼进风井", "#3a9afa", 6.5, 6.5, .012),
    "intake": ("进风运输平巷", "#2abdd0", 5.4, 4.7, .014),
    "access": ("穿脉及出矿联络", "#5fc7a0", 4.6, 4.2, .014),
    "raise": ("采场内等效通道", "#98d972", 4.2, 3.8, .019),
    "upper": ("上盘回风联络", "#e39171", 4.4, 4.1, .016),
    "return": ("分段回风平巷", "#ec7268", 5.2, 4.7, .014),
    "fan": ("回风井", "#ed5868", 6.6, 6.6, .013),
    "hoist": ("主提升井", "#fac956", 6.0, 6.0, .014),
    "station": ("井底车场及马头门", "#92a9fb", 6.4, 5.0, .014),
    "ore": ("溜井及卸矿联络", "#e7b660", 4.0, 4.0, .018),
    "crusher": ("破碎及装载联络", "#e68a44", 5.5, 4.6, .015),
    "service": ("机电与避险联络", "#af8add", 4.0, 3.6, .015),
    "water": ("水仓与泵房联络", "#4f92ed", 4.2, 3.8, .015),
    "atmos": ("虚拟地表边界", "#9eaac0", 20., 20., .001),
}
def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", "utf-8")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def ore_y(x, z):
    return 188 + (z - 760) * .245 + 16 * math.sin((x + 72) / 130) - x * .036


def at(p, digits=5):
    return [round(x, digits) for x in p]


def ore_center(x, z):
    return at([x, ore_y(x, z), z])


def site():
    nodes = {}
    edges, rooms, stopes, routes = [], [], [], []
    node_ids = {}
    def add(key, x, y, z):
        xyz = at((x, y, z))
        if key in nodes:
            assert nodes[key] == xyz, (key, nodes[key], xyz)
        else:
            assert tuple(xyz) not in node_ids, (key, xyz, node_ids.get(tuple(xyz)))
            node_ids[tuple(xyz)] = key
            nodes[key] = xyz
        return key

    def connect(a, b, kind, label, level=0):
        assert a != b and a in nodes and b in nodes
        no = len(edges) + 1
        cat, color, width, height, k = INFO[kind]
        e = dict(id=no, a=a, b=b, kind=kind, name=label, level=level,
                 width=width, height=height, k=k, length=math.dist(nodes[a], nodes[b]))
        edges.append(e)
        return no

    def chamber(code, title, kind, p, size, level):
        rooms.append(dict(code=code, name=title, kind=kind, p=at(p), size=size, level=level))

    add("PORT", -340, -80, 1002.55)
    add("A0", -187, -155, 1000)
    add("F0", 444, 350, 1070)
    add("R00", -340, 40, 986)
    connect("PORT", "R00", "ramp", "斜坡道洞口段", 920)
    ridx = ["PORT", "R00"]
    for ix, z in enumerate(LEVELS, 1):
        top = 986 if ix == 1 else z + 80
        for j in range(1, STEPS + 1):
            a = 2 * math.pi * j / STEPS
            rid = add(f"R{(ix-1)*STEPS+j:02d}", -450 + RADIUS * math.cos(a),
                      40 + RADIUS * math.sin(a), top + (z-top)*j/STEPS)
            connect(ridx[-1], rid, "ramp", f"+{z} 斜坡道 {j:02}", z)
            ridx.append(rid)
    routes.append(dict(id="ramp", name="从洞口至最深中段", nodes=ridx, key="ramp"))
    for ix, z in enumerate(LEVELS, 1):
        av = add(f"A{ix}", -187, -155, z)
        ret = add(f"F{ix}", 444, 350, z + 50)
        connect(f"A{ix-1}", av, "cage", f"副井进风至 +{z}", z)
        connect(ret, f"F{ix-1}", "fan", f"+{z+50} 回风井段", z)
        mid = add(f"J{ix}", -187, 40, z)
        connect(av, mid, "intake", f"+{z} 副井石门", z)
        start = f"R{ix*STEPS:02d}"
        upper = None
        for ci, x in enumerate(COLUMNS, 1):
            key = f"{ix}{ci}"
            foot = add("T"+key, x, 40, z)
            bot = add("B"+key, *ore_center(x, z))
            top = add("U"+key, *ore_center(x, z+50))
            high = add("H"+key, x, 350, z+50)
            if ci == 2:
                connect(start, mid, "intake", f"+{z} 西翼运输巷", z)
                start = mid
            connect(start, foot, "intake", f"+{z} 沿脉运输 {ci}", z)
            start = foot
            connect(foot, bot, "access", f"{z}-{ci} 出矿穿脉", z)
            slot = connect(bot, top, "raise", f"{z}-{ci} 采场等效风路", z)
            connect(top, high, "upper", f"{z}-{ci} 回风穿脉", z)
            if upper:
                connect(upper, high, "return", f"+{z+50} 回风巷 {ci-1}", z)
            upper = high
            stopes.append(dict(name=f"+{z} 中段 · {ci} 号采场", code=f"ST-{z}-{ci:02}",
                               level=z, x=x, bottom=nodes[bot], top=nodes[top], airway=slot,
                               dx=(83, 92, 85, 75, 62)[ci-1], dy=45+(ix*3+ci*2)%9,
                               state=("开拓", "准备", "回采", "充填", "留设")[(ci-ix+2)%5]))
        connect(upper, ret, "return", f"+{z+50} 回风石门", z)
    shared = len(edges)
    add("M0", -36, -155, 1000)
    for ix, z in enumerate(LEVELS, 1):
        m = add(f"M{ix}", -36, -155, z)
        connect(m, f"M{ix-1}", "hoist", f"+{z} 主井提升", z)
        connect(f"A{ix}", m, "station", f"+{z} 车场主联络", z)
        o = add(f"O{ix}", -75, -20, z)
        connect(f"T{ix}2", o, "ore", f"+{z} 卸矿硐室联络", z)
        if ix > 1:
            connect(f"O{ix-1}", o, "ore", f"溜井至 +{z}", z)
        elec = add(f"E{ix}", -240, -155, z)
        safe = add(f"K{ix}", -240, -100, z)
        pump = add(f"P{ix}", -240, -224, z-2)
        connect(f"A{ix}", elec, "service", f"+{z} 变电所联络", z)
        connect(elec, safe, "service", f"+{z} 避险硐室联络", z)
        connect(elec, pump, "water", f"+{z} 泵房联络", z)
        chamber("DB"+str(z), f"+{z} 中段变电硐室", "service", nodes[elec], [26, 18, 8], z)
        chamber("SR"+str(z), f"+{z} 避险硐室", "service", nodes[safe], [38, 17, 8], z)
        chamber("PM"+str(z), f"+{z} 排水泵房", "water", nodes[pump], [26, 18, 10], z)
        chamber("PL"+str(z), f"+{z} 车场", "station", [-125, -155, z], [82, 17, 8], z)
        chamber("OD"+str(z), f"+{z} 卸矿硐室", "ore", nodes[o], [22, 22, 12], z)
    add("ML", -36, -155, 540)
    add("OL", -75, -20, 552)
    add("CR", -75, -77, 548)
    add("MH", -36, -155, 520)
    connect("O5", "OL", "ore", "溜井下口", 540)
    connect("OL", "CR", "crusher", "破碎给矿联络", 540)
    connect("CR", "ML", "crusher", "破碎后装载带廊", 540)
    connect("ML", "M5", "hoist", "主井装载提升段", 540)
    connect("MH", "ML", "hoist", "主井井底水窝段", 540)
    connect("A5", "CR", "service", "破碎硐室检修联络", 540)
    for j in (1, 2):
        wp = add("WP"+str(j), -312, -216-18*j, 596)
        connect("P5", wp, "water", "主水仓 "+str(j), 600)
        chamber("WT"+str(j), "主水仓 "+str(j), "water", [-312, -216-18*j, 596], [75, 9, 8], 600)
    chamber("CR-1", "地下破碎硐室", "crusher", nodes["CR"], [33, 48, 22], 540)
    chamber("OB-1", "主井装载站", "hoist", nodes["ML"], [30, 30, 24], 540)
    physical = len(edges)
    assert physical <= 250, physical
    add("ATM", -105, -52, 1170)
    connect("F0", "ATM", "atmos", "地表等效边界 · 定风量")
    connect("ATM", "A0", "atmos", "地表等效边界 · 副井")
    connect("ATM", "PORT", "atmos", "地表等效边界 · 斜坡道")
    routes += [
        dict(name="中段出矿至主井", key="ore", id="ore", nodes=["B33", "T33", "T32", "O3",
             "O4", "O5", "OL", "CR", "ML", "M5", "M4", "M3", "M2", "M1", "M0"]),
        dict(name="副井至 760 中段", key="cage", id="crew", nodes=["A0","A1","A2","A3","J3","T32","T33","B33"]),
        dict(name="进风至回风井", key="intake", id="air", nodes=["A0","A1","A2","A3","J3",
             "T32","T33","B33","U33","H33","H34","H35","F3","F2","F1","F0"]),
        dict(name="采场至斜坡道", key="service", id="alt", nodes=["B33","T33","T32","J3","T31"]+
             list(reversed(ridx[:32]))),
    ]
    return dict(name="云岫铜矿", axes="ENZ", unit="m", levels=list(LEVELS), teaching=True,
                crs=CRS, z_datum=Z_DATUM, info=INFO, nodes=nodes, edges=edges, rooms=rooms, stopes=stopes,
                routes=routes, shared=shared, physical=physical, boundary=VENT_Q)


def spec_of(model, mode):
    """The shared IDs cover primary ventilation. Last 3 IDs in air mode are boundaries only."""
    assert mode in ("air", "physical")
    air = mode == "air"
    selected = model["edges"][:model["shared" if air else "physical"]]
    if air:
        selected = selected + model["edges"][model["physical"]:]
    points = set()
    up = {}
    ways = []
    for e in selected:
        u, v = e["a"], e["b"]
        points.update((u, v))
        if model["nodes"][u][:2] == model["nodes"][v][:2]:
            up[str(e["id"])] = [0, 1, 0]
        kw = {k:e[k] for k in ("id","width","height","k")}
        kw.update(name="YX%03d "%e["id"] + e["name"], **{"from":u, "to":v})
        if v == "ATM":
            kw["fixed_flow_m3s"] = model["boundary"]
        ways.append(kw)
    spec = dict(name="Yunxiu - " + ("air training" if air else "physical geometry"),
                nodes=[dict(id=k, x=x, y=y, z=z) for k,(x,y,z) in model["nodes"].items() if k in points],
                airways=ways, surface_elevation_m=1000)
    placement = dict(schema="mine-vent-placement/1",units="m",axes="ENZ",crs=CRS,z_datum=Z_DATUM,
                     axis_position="centre",up=[0,0,1], up_by_id=up,teaching=True,
                     source="手工构造的教学矿网，所有断面为矩形近似，风网末三条为虚拟闭合，禁止用于实矿。")
    return spec, placement


def checks(model):
    """Test topology independently of the workbench solver."""
    pts, edges = model["nodes"], model["edges"]
    actual = edges[:model["physical"]]
    graph = defaultdict(list)
    pairs = {}
    for e in actual:
        a,b=e["a"],e["b"]
        assert a != b and e["length"] > 1
        assert frozenset((a,b)) not in pairs
        graph[a].append(b)
        graph[b].append(a)
        pairs[frozenset((a,b))] = e
    def flood(root, removed):
        q = deque([root])
        seen = {root}
        while q:
            for v in graph[q.popleft()]:
                if v not in seen and v not in removed:
                    q.append(v)
                    seen.add(v)
        return seen
    assert set(graph) == set(pts) - {"ATM"} == flood("PORT", set())
    for item in model["routes"]:
        nn = item["nodes"]
        sel = [pairs[frozenset((a,b))] for a,b in zip(nn,nn[1:])]
        item.update(length=sum(e["length"] for e in sel), segments=[e["id"] for e in sel])
    for n in ["B%d%d"%(i,j) for i in range(1,6) for j in range(1,6)]:
        assert n in flood("PORT",{"A0"}) and n in flood("A0",{"PORT"})
    assert set(e["kind"] for e in edges[len(actual):]) == {"atmos"}
    assert all(min(s["bottom"][2],s["top"][2])==s["level"] for s in model["stopes"])
    grades=[]
    for e in actual:
        if e["kind"] == "ramp":
            p,q = pts[e["a"]],pts[e["b"]]
            assert p[2] > q[2]
            grades.append(100*(p[2]-q[2])/math.dist(p[:2],q[:2]))
    return dict(nodes=len(graph),edges=len(actual),shared=model["shared"],
                shaft_count=3,stope_count=len(model["stopes"]),room_count=len(model["rooms"]),
                connected=True, routes=len(model["routes"]), stope_links=25,
                levels=list(LEVELS), ramp_model_max_grade_pct=max(grades),
                ramp_length_m=model["routes"][0]["length"], total_axes_m=sum(e["length"] for e in actual),
                note="中心线连通检查，含采场等效通道、溜井等。不计虚拟风路，不代表掘进量或安全出口核定。")
