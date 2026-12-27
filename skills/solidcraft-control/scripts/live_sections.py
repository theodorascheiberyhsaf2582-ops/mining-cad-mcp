"""Parametric straight rectangular airways for a live SolidCraft document.

Each section uses Y across and Z high before the grade and azimuth rotations.
The axis X joins two named nodes. Native length and orientation update from the
same node parameters. These are separate calculation prisms, not excavated union.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import dist, hypot, isfinite, copysign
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


def exactly_rectangular(s):
    w, h = 500*s["width_m"], 500*s["height_m"]
    ref = [[-w,-h],[w,-h],[w,h],[-w,h]]
    points = s["section_xy_mm"]
    return (s["shape"] == "rectangle" and not s["equivalent"] and len(points) == 4
            and all(dist(a,b) < 1e-5 for a,b in zip(points,ref)))


@dataclass
class Chart:
    origin: tuple
    nodes: dict
    edges: dict
    stamp: str

    @classmethod
    def from_model(cls, model, stamp, ids=None):
        require(model.get("kind") == "network", "仅支持独立矩形网络。报告断面请继续用原工程。")
        require(re.fullmatch("[A-F0-9]{16}", stamp), "联动文档代号无效。")
        unique = set(ids) if ids is not None else None
        segs = [s for s in model["segments"] if unique is None or s["airway_id"] in unique]
        require(1 <= len(segs) <= 250 and (unique is None or len(segs)==len(ids)==len(unique)),
                "未找到完整的巷道范围。")
        require(all(exactly_rectangular(s) for s in segs), "只对中心对齐的真实矩形断面生成联动参数。")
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
        return cls(origin, nodes, edges, stamp)

    def parameters(self, spec):
        points = {n["id"]:n for n in spec["nodes"]}
        ways = {w["id"]:w for w in spec["airways"]}
        result = {p:points[n][axis] for n,names in self.nodes.items()
                  for p,axis in zip(names,"xyz")}
        for i, (start,end,_) in self.edges.items():
            w = ways[i]
            require((start,end)==(w["from"],w["to"]), "风路两端与联动基准不符。")
            result["W_"+segment_id(i)] = w["width"]
            result["H_"+segment_id(i)] = w["height"]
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
                corner=[0,"-"+width+"/2","-"+height+"/2"])
            put("solid.move",name="Grade_"+tag,bodies=[body],axis=[0,1,0],angle=tilt)
            put("solid.move",name="Place_"+tag,bodies=[body],axis=[0,0,1],angle=yaw,translate=pos)
        return out

    def geometry(self, spec):
        pts = {p["id"]:[p[k] for k in "xyz"] for p in spec["nodes"]}
        ways = {w["id"]:w for w in spec["airways"]}
        result = {}
        for i,(a,b,body) in self.edges.items():
            A,B = pts[a],pts[b]
            length = dist(A,B)
            require(number(length) and length>0, "巷道两端必须是不同的有效坐标。")
            x,y,z = [(q-p)/length for p,q in zip(A,B)]
            h = hypot(x,y)
            u = [-y/h,x/h,0] if h else [copysign(1,z),0,0]
            v = [-z*u[1],z*u[0],x*u[1]-y*u[0]]
            w,t = ways[i]["width"],ways[i]["height"]
            centre = [((p+q)*.5-o)*1000 for p,q,o in zip(A,B,self.origin)]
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
        require(report["units"]=="mm" and not report["truncated"] and not report["bodies_truncated"]
                and not report["timeline_truncated"] and report["marker"]==3*count
                and report["timeline_total"]==len(report["timeline"])==3*count
                and report["bodies_total"]==len(report["bodies"])==count and not report["active_sketch"],
                "联动文档的单位、历史位置或实体清单已变。")
        require(not self.read_parameters(spec,report), "SolidCraft 数值和拟应用版本不一致。")
        for j,i in enumerate(self.edges):
            for k,(prefix,kind) in enumerate((("Drift_","BoxFeature"),("Grade_","MoveFeature"),("Place_","MoveFeature"))):
                index = 3*j+k
                step = report["timeline"][index]
                tag = prefix+segment_id(i)+("_MC_"+self.stamp if not index else "")
                require(step["id"]==index+1 and step["name"]==tag and step["type"]==kind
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
        return dict(bodies=count, parameters=len(report["params"]), features=3*count,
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
