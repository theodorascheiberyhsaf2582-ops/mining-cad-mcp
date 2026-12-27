"""Selected-junction exchange between a live H line drawing and a DESIGN network.

The caller observes the two original windows. This module accepts only coordinates
and named branch data, never process commands. A draft change is automatic after
a verified sample. A delivery stays pending until the other window is re-read.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re
import uuid

from mine_link import need
import sync_model as M
import sync_store as S
import sync_live as R
import sync_live_selection as X

APPS = ("3dmine", "ventsim")
MODES = ("prepare", "bind", "follow", "resolve", "release")
KEYS = {"session", "revision", "live_revision", "mode"}
LEG = {"airway_id", "index", "name", "start", "end", "length", "slope", "fixed"}


def schemas(a, pin, sha, axis):
    def obj(**props):
        return dict(type="object", properties=props, required=list(props), additionalProperties=False)

    def arr(item, lo=1, hi=X.LIMIT):
        return dict(type="array", items=item, minItems=lo, maxItems=hi)

    def word(name):
        return a.string(name, 160)

    num = dict(type="number")
    ix = dict(type="integer", minimum=0, maximum=2**52)
    xyz = arr(num, 3, 3)
    window = dict(id=dict(ix, minimum=1), leaf=word("已打开的工作文件名，不带路径。"), node=word("共点编号"))
    mine = obj(**window, axes=arr(obj(airway_id=axis, start_m=xyz, end_m=xyz)))
    branch = obj(airway_id=axis, index=ix, name=word("风路名称"), start=word("入口"), end=word("出口"),
                 length=num, slope=num, fixed=a.flag("是否为固定长度。固定长度不参与。"))
    vent = obj(**window, total=dict(ix, minimum=1), point_m=xyz, branches=arr(branch))
    return {"sync_live_joint": a.tool(
        "3DMine 与 Ventsim 原位共点联动",
        "prepare 按 airway_id、endpoint、scope(full 或 joint) 新建一份 H 轴线副本，仅首次需要。"
        "bind 传 mine、ventsim 各两次完整实读绑定同一共点。follow 带上一步 cursor 和来自一端的两次实读，"
        "自动更新草稿并给出另一端坐标，需在原窗口应用并用 follow 复读才完成。"
        "冲突后 resolve 需两端新读数和 choice，release 解除。工具不接管键鼠、不直接改写 CAD、不执行 F5。",
        dict(pin, mode=a.string("本步操作", 12, enum=list(MODES)), cursor=sha,
             airway_id=axis, endpoint=a.string("该段共点所在端", 5, enum=["start", "end"]),
             scope=a.string("输出全部轴线或仅相邻段", 5, enum=["full", "joint"]),
             mine=arr(mine, 2, 2), ventsim=arr(vent, 2, 2),
             choice=a.string("经复核的冲突取值", 8, enum=[*APPS, "draft"])),
        list(pin)+["mode"], writes=True)}


def _point(p):
    need(X._point(p)==p and all(x==round(x, 1) for x in p),
         "该共点需要两端均能表示的 0.1 米坐标。没有对原数据取整。")
    return list(p)


def _distinct(rows, node, point):
    # A one-decimal move box cannot distinguish coincident display positions.
    for row in rows:
        for side in ("start", "end"):
            if row[side+"_node"] != node:
                other = row[side+"_m"]
                need(any(abs(n-q)>.050000001 for n, q in zip(point, other)),
                     "移动框的显示精度下与另一节点重合，不能锁定原生对象。")


def _metrics(first, last):
    flat = math.dist(first[:2], last[:2])
    need(flat>=.1, "该段为竖井或近垂直段，无法从坡度框核对。")
    return math.dist(first, last), (last[2]-first[2])*100/flat


def _relative(rows, node, point):
    _distinct(rows, node, _point(point))
    legs = {}
    for axis in X._axes(rows, node):
        other = axis["start_m" if axis["end"]=="end" else "end_m"]
        first, last = (other, point) if axis["end"]=="end" else (point, other)
        length, slope = _metrics(first, last)
        legs[axis["airway_id"]] = dict(length_m=length, slope_percent=slope,
                                      endpoint=axis["end"], other_m=other)
    return legs


def capability(rows, node, point):
    try:
        legs = _relative(rows, node, point)
    except ValueError as exc:
        return dict(available=False, reason=str(exc))
    return dict(available=True, node=node, point_m=list(point), step_m=.1, airways=sorted(legs),
                instruction="3DMine 逐根核对共点，Ventsim 清空选择，用移动工具单击节点，复读原始坐标和各相邻风路。")


def prepare(room, pair, args):
    """Produce a unique H view once. Refuse overwrites, including user-edited copies."""
    import native_geometry as G
    need(args.keys()==KEYS|{"airway_id", "endpoint", "scope"} and args["scope"] in ("full", "joint"),
         "准备轴线时需给出风路编号、端点及 full 或 joint。")
    state, _ = pair
    guide = X.guide(room, pair, args["airway_id"], args["endpoint"])
    rows = room.project(*pair)["segments"]
    node = guide["mine"]["node"]
    focus = _relative(rows, node, M.xyz(pair[1])[node])
    selected = [s for s in rows if args["scope"]=="full" or s["airway_id"] in focus]
    need(0<len(selected)<=1000, "轴线副本最多 1000 层，请选 joint 单独核对。")
    # Active layer names and the filename are ASCII even on non-UTF-8 H releases.
    layers, strings = {}, []
    for row in selected:
        i = row["airway_id"]
        label = f"AX_V{i}"
        ends = tuple(tuple(row[k]) for k in ("start_m", "end_m"))
        layers[label] = ((255, 211, 75) if i in focus else
                         (183, 140, 241) if row.get("role")=="external" else (56, 196, 202))
        strings.append(G.String(label, ends))
    filename = f"Joint_V{args['airway_id']:03d}_{args['endpoint'][0]}_{uuid.uuid4().hex[:12]}.3ds"
    data = G._write_strings(G.Model(strings, [], layers, [])).replace(
        G.cab.STRINGS.encode('ascii')+b", ", filename.encode('ascii')+b", ", 1)
    need(G._read_strings(data)==strings, "轴线文件在内存回读时坐标不一致。")
    with room.gate, S.locked(room.root, wait=R.LOCK_WAIT):
        room._stable()
        need(room._read()["live_revision"]==state["live_revision"], "准备轴线期间草稿已变化。")
        folder = S.local(room.folder/"轴线副本")
        folder.mkdir(exist_ok=True, parents=True)
        path = S.local(folder/filename)
        with path.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        check = S.file(path).read_bytes()
        need(check==data and G._read_strings(check)==strings, "请勿使用未能回读的轴线文件。")
    return dict(ok=True, phase="prepared", node=node, file=path.relative_to(room.work).as_posix(),
                sha256=hashlib.sha256(data).hexdigest(), count=len(strings), airways=sorted(focus),
                session=room.name, revision=room.revision, live_revision=state["live_revision"],
                scope=args["scope"], native_write=False, opened=False, production_approval=False,
                note="首次打开这份 3DS 轴线和相同基准的 VSM 独立副本。后续在原窗口改动，无需再次生成。")


def _vent(rows, obs, node):
    X._envelope(obs, "ventsim")
    need(obs.keys()=={"id", "leaf", "node", "point_m", "total", "branches"} and
         type(obs["total"]) is int and obs["total"]==len(rows) and
         X._label(obs["node"]) and obs["node"]==node and type(obs["branches"]) is list,
         "请复核原生窗口、节点及风路总数，不能选择断开或拆分后的风网。")
    point = _point(obs["point_m"])
    geometry = _relative(rows, node, point)
    star = {s["airway_id"]:s for s in X._star(rows, node)}
    need(len(obs["branches"])==len(star), "请复读该点所有相邻风路。")
    identity, indices = {}, set()
    for line in obs["branches"]:
        need(type(line) is dict and line.keys()==LEG and line["fixed"] is False and
             type(line["index"]) is int and 0<=line["index"]<len(rows) and line["index"] not in indices and
             type(line["airway_id"]) is int and line["airway_id"] in star and line["airway_id"] not in identity,
             "索引重复、固定长度或所选风路不属于这个节点。")
        i = line["airway_id"]
        row, expected = star[i], geometry[i]
        ends = [line["start"], line["end"]]
        model = [row["start_node"], row["end_node"]]
        need(all(X._label(line[k]) for k in ("start", "end", "name")) and
             line["name"]==row["airway_name"] and set(ends)==set(model),
             f"V{i:03d} 的名称、入口或出口与基准不符。")
        direction = 1 if ends==model else -1
        need(all(M.finite(line[k]) and line[k]==round(line[k], 1) for k in ("length", "slope")) and
             line["length"]>0 and abs(line["length"]-expected["length_m"])<=.05001 and
             abs(line["slope"]-direction*expected["slope_percent"])<=.05001,
             f"V{i:03d} 的长度或坡度与该坐标不符。请退出编辑后重新逐条选取。")
        identity[i] = (line["index"], line["name"], *ends, direction)
        indices.add(line["index"])
    return (obs["id"], obs["leaf"], node, identity), point


def _measure(rows, app, samples, node):
    if app=="3dmine":
        identity, values, _ = X._read(rows, app, samples)
        need(identity[2]==node, "请保持绑定位置，变更共点需先解除。")
        point = _point(values["node:"+node])
        _relative(rows, node, point)
        return identity, point
    need(type(samples) is list and len(samples)==2, "请独立复核两次原始坐标和风路属性。")
    first, second = (_vent(rows, item, node) for item in samples)
    need(first==second and samples[0]==samples[1], "两次 Ventsim 实读不同，请完成编辑并重选。")
    return first


def _target(rows, link, app):
    """No window addresses, clicks or process commands. Preserve user-selected directions."""
    node, to, before = link["node"], link["target"], link["seen"][app]
    plan = dict(app=app, node=node, from_m=before, target_m=to,
                delta_m=[round(b-a,1) for a,b in zip(before,to)], confirm_by="follow")
    legs = _relative(rows, node, to)
    if app=="3dmine":
        plan["axes"] = [dict(airway_id=i, endpoint=side, row=1 if side=="start" else 2,
                             other_m=other) for i,other,side in link["identity"][app][3]]
        plan["instruction"] = "检查每段的另一端和原坐标，更新所有共点，逐根重选后复读两次。"
    else:
        ids = link["identity"][app][3]
        plan["branches"] = [
            dict(airway_id=i, index=ids[i][0], name=ids[i][1], start=ids[i][2], end=ids[i][3],
                 length_m=round(leg["length_m"],6),
                 slope_percent=round(leg["slope_percent"]*ids[i][-1],6)) for i,leg in sorted(legs.items())]
        plan["instruction"] = ("清空选集，用移动工具单击节点。核对原始坐标并指定新坐标。"
                               "重新点选读取原始坐标，再逐段核对编号、长度与坡度。")
    return plan


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _filename(room):
    return S.local(room.folder/(room.revision+".joint.json"))


def _summary(state, link, phase):
    return dict(schema="mine-joint/1", revision=state["revision"], live_revision=state["live_revision"],
                seq=state["seq"], node=link["node"], airways=link["airways"], phase=phase,
                source=link["source"], time=_now(), observed=dict(link["observed"]),
                target_m=list(link["target"]), points=deepcopy(link["seen"]))


def _save(room, receipt):
    # This is a display-only note. It never grants authority to edit either document.
    try:
        with room.gate, S.locked(room.root, wait=R.LOCK_WAIT):
            room._stable()
            if room._read()["live_revision"]!=receipt["live_revision"]:
                return False
            S.local(room.folder).mkdir(exist_ok=True)
            S.write(_filename(room), dict(receipt, digest=M.digest(receipt)))
            return True
    except (OSError, ValueError, S.SessionBusy):
        return False

def _read_status(room, revision):
    path = _filename(room)
    if not os.path.lexists(path):
        return dict(phase="off")
    doc = json.loads(S.file(path, 32*1024).read_bytes())
    need(type(doc) is dict and doc.keys()=={"schema","revision","live_revision","seq","node","airways",
         "phase","source","time","observed","target_m","points","digest"} and doc.pop("digest")==M.digest(doc)
         and doc["schema"]=="mine-joint/1" and doc["revision"]==room.revision, "共点回执摘要有误。")
    R._require_pin(doc["live_revision"])
    need(X._label(doc["node"]) and doc["node"] in M.xyz(room.spec) and
         type(doc["seq"]) is int and doc["seq"]>=0 and type(doc["airways"]) is list and
         all(type(i) is int for i in doc["airways"]) and
         doc["airways"]==sorted(s["airway_id"] for s in X._axes(list(room.index.values()),doc["node"])) and
         doc["phase"] in ("aligned","pending","conflict","released") and
         doc["source"] in ("bind", *APPS, "draft") and
         all(type(doc[k]) is dict and doc[k].keys()==set(APPS) for k in ("observed","points")) and
         all(type(t) is str and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}\+00:00", t)
             for t in [doc["time"], *doc["observed"].values()]), "共点回执内容有误。")
    target = _point(doc["target_m"])
    match = all(_point(p)==target for p in doc["points"].values())
    if doc["phase"] in ("aligned","pending"):
        need(match==(doc["phase"]=="aligned"), "共点回执与坐标不一致。")
    if revision!=doc["live_revision"]:
        doc["phase"] = "stale"
    return doc


class Joint:
    """One explicitly bound pair per stdio connection. No client-supplied commands."""
    def __init__(self):
        self.link = None

    def status(self, room, revision):
        try:
            info = _read_status(room, revision)
            mine = self.link
            return dict(info, this_connection=bool(mine and mine["summary"]==info),
                        native_write=False, background=False)
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            return dict(phase="unreadable", this_connection=False, native_write=False, background=False)

    def exchange(self, room, args):
        mode = args.get("mode")
        need(KEYS<=args.keys() and mode in MODES and args["session"]==room.name and
             args["revision"]==room.revision, "请核对共点操作、会话和版本。")
        R._require_pin(args["live_revision"])
        pair = room.snapshot(verify=True)
        state, spec = pair
        need(args["live_revision"]==state["live_revision"], "草稿已变更，请先复核当前版本。")
        if mode=="prepare":
            return prepare(room, pair, args)
        rows = room.project(*pair)["segments"]
        inputs = {k:args[name] for k,name in zip(APPS,("mine","ventsim")) if name in args}
        if mode=="bind":
            need(not self.link and args.keys()==KEYS|{"mine","ventsim"} and type(args["mine"]) is list and
                 len(args["mine"])==2 and type(args["mine"][0]) is dict and X._label(args["mine"][0].get("node")),
                 "请先解除已有共点，绑定时两端各需两次完整读数。")
            node = args["mine"][0]["node"]
            need(node in M.xyz(spec), "共点不在当前草稿中。")
            point = _point(M.xyz(spec)[node])
            legs = _relative(rows, node, point)
            link = dict(node=node, target=point, airways=sorted(legs), identity={}, seen={}, observed={},
                        source="bind", conflict=False, anchors={i:t["other_m"] for i,t in legs.items()})
        else:
            need(self.link and args.get("cursor")==self.link["cursor"],
                 "共点未绑定或回执已用过。请使用同一连接最近一次有效回执。")
            link = deepcopy(self.link)
            node = link["node"]
            if mode=="release":
                need(args.keys()==KEYS|{"cursor"}, "解除无需添加其他参数。")
                self.link = None
                return self._result(room, pair, link, "released", False, [])
            optional = {"choice"} if mode=="resolve" else set()
            need(args.keys()==KEYS|{"cursor"}|optional|({"mine","ventsim"}&args.keys()),
                 "共点参数有误，请勿混用操作。")
            if mode=="follow":
                need(len(inputs)==1 and not link["conflict"], "每次跟随只读一端，冲突时请先双端复核。")
            else:
                need(link["conflict"] and len(inputs)==2 and args["choice"] in (*APPS, "draft"),
                     "解决冲突需同时重新读取两端并指定来源。")
            point = _point(M.xyz(spec)[node])
            legs = _relative(rows, node, point)
            need(link["anchors"]=={i:t["other_m"] for i,t in legs.items()},
                 "相邻风路的外端已变化，请重新核对后绑定。")
        old = deepcopy(link["seen"])
        for app, samples in inputs.items():
            identity, position = _measure(rows, app, samples, node)
            need(mode=="bind" or identity==link["identity"][app],
                 "窗口、文件、编号或轴线方向发生变化，未接收。")
            link["identity"][app] = identity
            link["seen"][app] = position
            link["observed"][app] = _now()
        commit = None
        if mode=="bind":
            need(link["identity"]["3dmine"][0]!=link["identity"]["ventsim"][0] and
                 all(p==point for p in link["seen"].values()), "请用不同窗口绑定，并先核齐两端与草稿的共点。")
        elif mode=="resolve":
            choice = args["choice"]
            link.update(conflict=False, source=choice)
            if choice in APPS and link["seen"][choice]!=point:
                commit = choice
        else:
            app = next(iter(inputs))
            here = link["seen"][app]
            if point!=link["target"]:
                link["source"] = "draft"
            if here!=point and here!=old[app]:
                # Only a clean baseline can initiate a new change. An unconfirmed
                # peer or concurrent desk motion must not be silently overwritten.
                if point==link["target"] and all(p==point for p in old.values()):
                    commit = app
                    link["source"] = app
                else:
                    link["conflict"] = True
        if commit:
            point = link["seen"][commit]
            pair = room.edit(state["live_revision"], actor=commit, native={"node:"+node:point})
        link["target"] = point
        pending = [k for k in APPS if link["seen"][k]!=point]
        phase = "conflict" if link["conflict"] else "pending" if pending else "aligned"
        plans = [] if link["conflict"] else [_target(rows, link, k) for k in pending]
        result = self._result(room, pair, link, phase, bool(commit), plans)
        self.link = link
        return result

    def _result(self, room, pair, link, phase, changed, plans):
        state, _ = pair
        summary = _summary(state, link, phase)
        link["summary"] = summary
        result = dict(**deepcopy(summary), ok=True, session=room.name, changed=changed,
                      affected=state["events"][-1]["changed"] if changed else [],
                      plans=plans, receipt_saved=_save(room, summary),
                      flow_source=room.project(*pair)["flow_source"],
                      invalidates_saved=room.doc["flow_source"]=="saved" and bool(state["delta"]),
                      native_write=False, background=False, production_approval=False,
                      native_solver_verified=False)
        if phase!="released":
            link["cursor"] = M.digest([uuid.uuid4().hex, summary])
            result["cursor"] = link["cursor"]
        return result
