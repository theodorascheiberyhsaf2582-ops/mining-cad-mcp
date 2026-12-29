"""Parametric straight rectangular airways for a live SolidCraft document.

Each section uses Y across and Z high before roll, grade and azimuth rotations.
The axis X joins two named nodes. Native length and orientation update from the
same node parameters. These are separate calculation prisms, not excavated union.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import atan2, degrees, dist, hypot, isfinite
import re

from solid_live import require


def number(x):
    return type(x) in (int,float) and abs(x)<=1.e100 and isfinite(x)


def metric(x):
    require(number(x) and abs(x) <= 1.e8, "节点或断面参数无效。")
    return f"{float(x):.15g} m"


def segment_id(i):
    require(type(i) is int and 1 <= i < 10**9, "风路编号不在联动范围内。")
    return f"V{i:03d}"


def exactly_rectangular(s, axis_position="centre"):
    w, h = 500*s["width_m"], 500*s["height_m"]
    bottom,top = (0.,2*h) if axis_position=="floor_centre" else (-h,h)
    ref = [[-w,bottom],[w,bottom],[w,top],[-w,top]]
    points = s["section_xy_mm"]
    return (s["shape"] == "rectangle" and not s["equivalent"] and len(points) == 4
            and all(len(a)==2 and all(number(x) for x in a) and dist(a,b)<1e-5 for a,b in zip(points,ref)))


def direction(value):
    require(isinstance(value,(list,tuple)) and len(value)==3 and
            all(number(x) and abs(x)<=1e6 for x in value) and hypot(*value)>1e-8,
            "缺少有效的断面朝向。")
    norm = hypot(*value)
    return tuple(x/norm for x in value)


def frame(a, b, up, edge):
    """Right-handed ENZ axes. Use the same projected up as the source mesh."""
    length = dist(a,b)
    require(number(length) and 1e-5<=length<=1e5, "巷道两端距离无效。")
    x,y,z = [(q-p)/length for p,q in zip(a,b)]
    # Only old, unplaced charts use the historic shaft fallback.
    p,q,r = up if up is not None else ((0.,0.,1.) if x or y else (0.,1.,0.))
    across = (q*z-r*y, r*x-p*z, p*y-q*x)
    size = hypot(*across)
    require(size>1e-6, f"{segment_id(edge)} 的断面朝向与轴线平行或过于接近，请核对定位依据。")
    i,j,k = u = tuple(m/size for m in across)
    v = y*k-z*j,z*i-x*k,x*j-y*i
    return length,u,v


def roll_angle(up, x, y, z, h, length):
    """Rotate about local X before grade and yaw. Keep the formula live on node edits."""
    if up is None:
        return None
    a,b,c = up
    if not a and not b:
        return None if c>0 else "180 deg"
    # The ordinary yaw frame uses horizontal U=(-dy,dx,0)/h and V=axis cross U.
    # atan2(-up.U,up.V), multiplied through by length*h, avoids small divisors.
    # A vertical shaft instead uses U=(sign(dz),0,0) and V=(0,1,0).
    vertical = degrees(atan2(-a,b))
    A,B,C = (f"({v:.17g})" for v in up)
    return (f"if(eq({h},0 mm),if(gt({z},0 mm),{vertical:.17g} deg,{-vertical:.17g} deg),"
            f"atan2(({A}*{y}-{B}*{x})*{length},"
            f"{C}*({x}*{x}+{y}*{y})-({A}*{x}+{B}*{y})*{z}))")


@dataclass
class Chart:
    origin: tuple
    nodes: dict
    edges: dict
    stamp: str
    axis_position: str = "centre"
    ups: dict = field(default_factory=dict)

    @classmethod
    def from_model(cls, model, stamp, ids=None, *, placement=None):
        require(model.get("kind") == "network", "仅支持独立矩形网络。报告断面请继续用原工程。")
        require(re.fullmatch("[A-F0-9]{16}", stamp), "联动文档代号无效。")
        unique = set(ids) if ids is not None else None
        segs = [s for s in model["segments"] if unique is None or s["airway_id"] in unique]
        require(1 <= len(segs) <= 250 and (unique is None or len(segs)==len(ids)==len(unique)),
                "未找到完整的巷道范围。")
        axis,ups = "centre",{}
        if placement is not None:
            require(isinstance(placement,dict) and placement.get("axis_position") in ("centre","floor_centre")
                    and isinstance(placement.get("up_by_id",{}),dict), "断面定位依据不完整。")
            axis = placement["axis_position"]
            default = placement.get("up")
            direction(default)
            custom = placement.get("up_by_id",{})
            for s in segs:
                i = s["airway_id"]
                ups[i] = direction(custom.get(str(i),default))
                if "u_axis" in s or "v_axis" in s:
                    _,u,v = frame(s["start_m"],s["end_m"],ups[i],i)
                    require(all(k in s and len(s[k])==3 and dist(s[k],ref)<1e-7
                                for k,ref in (("u_axis",u),("v_axis",v))), "定位朝向与已发布断面不一致。")
        require(all(exactly_rectangular(s,axis) for s in segs), "断面与中心或底板中点定位不符，或不是真实矩形。")
        origin = tuple(model["origin_m"])
        require(len(origin)==3 and all(number(x) for x in origin), "缺少局部坐标基点。")
        edges = {s["airway_id"]:(s["start_node"],s["end_node"],s["body"]) for s in segs}
        require(len(edges)==len(segs) and len({e[2] for e in edges.values()}) == len(segs),
                "风路或实体编号重复。")
        for i, (a,b,body) in edges.items():
            segment_id(i)
            require(re.fullmatch("S[0-9]{4}",body) and a!=b, "实体或节点编号无效。")
        names = sorted({n for a,b,_ in edges.values() for n in (a,b)})
        short = [n for n in names if re.fullmatch("[A-Za-z0-9_]{1,26}", n)]
        safe = len(short)==len(names)==len({n.lower() for n in short})
        nodes = {n: tuple(c+"_"+(n if safe else f"MC{j:04d}") for c in "ENZ")
                 for j,n in enumerate(names,1)}
        return cls(origin, nodes, edges, stamp, axis, ups)

    def sections(self, spec):
        pts = {p["id"]:[p[k] for k in "xyz"] for p in spec["nodes"]}
        ways = {w["id"]:w for w in spec["airways"]}
        for i,(a,b,body) in self.edges.items():
            edge = ways[i]
            require((a,b)==(edge["from"],edge["to"]), "风路两端与联动基准不符。")
            w,t = edge["width"],edge["height"]
            A,B = pts[a],pts[b]
            require(all(number(n) for n in (*A,*B,w,t)) and min(w,t)>0, "节点或断面参数无效。")
            length,u,v = frame(A,B,self.ups.get(i),i)
            yield i,body,A,B,w,t,length,u,v

    def parameters(self, spec):
        points = {n["id"]:n for n in spec["nodes"]}
        result = {p:points[n][axis] for n,names in self.nodes.items()
                  for p,axis in zip(names,"xyz")}
        # Preflight every incident axis before a parameter transaction can start.
        for i,_,_,_,w,h,*_ in self.sections(spec):
            result["W_"+segment_id(i)] = w
            result["H_"+segment_id(i)] = h
        return result

    def commands(self, spec):
        out = []
        def put(command, **params):
            out.append(dict(command=command,params=params))
        for name,value in self.parameters(spec).items():
            put("parameters.add", name=name,expression=metric(value),unit="m")
        for idx,(i,(a,b,body)) in enumerate(self.edges.items()):
            x,y,z = (f"({q}-{p})" for p,q in zip(self.nodes[a],self.nodes[b]))
            h = f"sqrt({x}*{x}+{y}*{y})"
            length = f"sqrt({x}*{x}+{y}*{y}+{z}*{z})"
            tilt = f"-atan2({z},{h})"
            yaw = f"if(eq({h},0 mm),if(gt({z},0 mm),-90 deg,90 deg),atan2({y},{x}))"
            pos = [f"{key} - ({metric(o)})" for key,o in zip(self.nodes[a],self.origin)]
            tag = segment_id(i)
            width, height = "W_"+tag, "H_"+tag
            put("solid.box", name="Drift_"+tag+("_MC_"+self.stamp if idx==0 else ""),
                body_name=body,operation="new",length=length,width=width,height=height,
                corner=[0,"-"+width+"/2",0 if self.axis_position=="floor_centre" else "-"+height+"/2"])
            roll = roll_angle(self.ups.get(i),x,y,z,h,length)
            if roll is not None:
                put("solid.move",name="Roll_"+tag,bodies=[body],axis=[1,0,0],angle=roll)
            put("solid.move",name="Grade_"+tag,bodies=[body],axis=[0,1,0],angle=tilt)
            put("solid.move",name="Place_"+tag,bodies=[body],axis=[0,0,1],angle=yaw,translate=pos)
        return out

    def geometry(self, spec):
        result = {}
        for _,body,A,B,w,t,length,u,v in self.sections(spec):
            offset = t*500 if self.axis_position=="floor_centre" else 0.
            centre = [((p+q)*.5-o)*1000+n*offset for p,q,o,n in zip(A,B,self.origin,v)]
            span = [(abs(q-p)+abs(m*w)+abs(n*t))*500 for p,q,m,n in zip(A,B,u,v)]
            result[body] = dict(center=centre,
                 bbox={"min":[c-r for c,r in zip(centre,span)],"max":[c+r for c,r in zip(centre,span)]},
                 volume_mm3=w*t*length*1e9)
        return result

    def read_parameters(self, spec, report):
        """Only independent plain lengths may travel back, never executable expressions."""
        reference = self.parameters(spec)
        values = {}
        for p in report["params"]:
            name = p["name"]
            require(name in reference and name not in values and not p["error"] and not p["model"]
                    and number(p["value"]) and p["unit"]=="m"
                    and re.fullmatch(r"\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\s*(?:mm|cm|m)?\s*",
                                     p["expression"]), "联动参数列表、单位或表达式已变更。只支持独立数值。")
            values[name] = p["value"]/1000
        require(reference.keys()==values.keys(), "SolidCraft 参数不完整。")
        changes = {}
        for n,names in self.nodes.items():
            if any(abs(values[k]-reference[k]) > 1.e-8 for k in names):
                changes["node:"+n] = [values[k] for k in names]
        for i in self.edges:
            for c,field in (("W_","width"),("H_","height")):
                key = c+segment_id(i)
                if abs(values[key]-reference[key]) > 1.e-9:
                    changes[f"edge:{i}:{field}"] = values[key]
        return changes

    def verify(self, spec, report):
        """Independent ENZ check, including vertical shafts and every incident branch."""
        count = len(self.edges)
        features = [c for c in self.commands(spec) if c['command'].startswith('solid.')]
        require(report["units"]=="mm" and not report["truncated"] and not report["bodies_truncated"]
                and not report["timeline_truncated"] and report["marker"]==len(features)
                and report["timeline_total"]==len(report["timeline"])==len(features)
                and report["bodies_total"]==len(report["bodies"])==count and not report["active_sketch"],
                "联动文档的单位、历史位置或实体清单已变。")
        require(not self.read_parameters(spec,report), "SolidCraft 数值和拟应用版本不一致。")
        for index,(step,cmd) in enumerate(zip(report["timeline"],features)):
            kind = "BoxFeature" if cmd["command"]=="solid.box" else "MoveFeature"
            require(step["id"]==index+1 and step["name"]==cmd["params"]["name"] and step["type"]==kind
                    and not any(step.get(f) for f in ("error","warning","suppressed","rolled_back")),
                    "发现非联动特征、失效或隐藏的历史步骤。")
        pos = rel = 0.
        remaining = self.geometry(spec)
        for body in report["bodies"]:
            g = remaining.pop(body["name"],None)
            require(g and body.get("closed") is True and body["faces"]==6 and body["edges"]==12
                    and body["vertices"]==8 and body["face_types"]=={"plane":6} and not body.get("notes"),
                    "预期的封闭直棱柱拓扑不符。")
            for actual,expected in [(body["center_of_mass"],g["center"])]+[
                    (body["bbox"][k],g["bbox"][k]) for k in ("min","max")]:
                require(len(actual)==3 and all(number(c) for c in actual), "SolidCraft 测量数值无效。")
                pos = max(pos,dist(actual,expected))
            require(number(body["volume_mm3"]) and g["volume_mm3"] > 0, "SolidCraft 体积无效。")
            rel = max(rel,abs(body["volume_mm3"]/g["volume_mm3"]-1))
        require(not remaining and pos <= .001 and rel <= 1.e-7, "包围盒、形心或体积复核未通过。")
        return dict(bodies=count, parameters=len(report["params"]), features=len(features),
                    max_position_error_mm=pos, max_relative_volume_error=rel)

    def definitions(self, spec):
        rows = []
        for step in self.commands(spec):
            p = step["params"]
            if step["command"]=="solid.box":
                body = [p['body_name']]
                rows.append(dict(body_names=body,requested_body_names=body,operation="new_body",
                                 **{n:p[n] for n in ("length","width","height","corner")}))
            elif step["command"]=="solid.move":
                rows.append(dict(angle=p["angle"],bodies=p["bodies"],rotate_axis=p["axis"],
                                 translate=p.get("translate",["0","0","0"])))
        return rows

    def crossings(self, report):
        require(report["checked"]==len(self.edges) and not report["truncated"] and not report["unchecked"]
                and not report["budget_exceeded"] and not report["pairs_not_checked"]
                and len(report["interferences"])==report["count"], "实体干涉检查未完整执行。")
        links = {v[2]:set(v[:2]) for v in self.edges.values()}
        joints,other,seen = [],[],set()
        for pair in report["interferences"]:
            a,b = pair["a"],pair["b"]
            require(a!=b and a in links and b in links, "干涉报告实体编号无效。")
            key = tuple(sorted((a,b)))
            require(key not in seen,"实体干涉报告含重复记录。")
            seen.add(key)
            shared = sorted(links[a] & links[b])
            if shared:
                joints.append([a,b,"独立巷道棱柱的共有端点。只核对联动，未扣除交汇量。"])
            else:
                other.append([a,b])
        return joints,other
