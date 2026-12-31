"""Shared local working draft. No edits to sealed revisions or open CAD source files.

Every editor starts from the same immutable revision. A small compare-and-swap
record carries only geometry / friction changes between Workbench, MCP and native
adapters. Draft flow is always discarded when input changes.
"""
from __future__ import annotations

import math
import json
import os
import re
import threading
import time
from collections import deque
from copy import deepcopy
from datetime import datetime, timezone

import mine_link as L
from mine_link import need
import sync_model as M
import sync_store as S
import sync_scenarios as C

SCHEMA = "mine-live/1"
ACTORS = {"desk":"工作台","mcp":"MCP","solidcraft":"SolidCraft","ventsim":"Ventsim","paired":"原生副本合并",
          "3dmine":"3DMine","facilities":"通风设施","undo":"撤回","reset":"恢复基准"}
MAX_BYTES = 4*1024*1024
MAX_TRAIL = 24
LOCK_WAIT = 1.5


def changed_ids(spec, delta):
    """One coordinate belongs to an entire node, not to just one polyline end."""
    return sorted(e["id"] for e in spec["airways"] if any(key in delta for key in (
        "node:"+e["from"], "node:"+e["to"], *(f"edge:{e['id']}:{k}" for k in ("width","height","k","control")))))


def merge(common, draft, incoming):
    """Keep non-overlapping edits. Return conflicting keys instead of choosing a winner."""
    mine = M.diff(common, draft)
    theirs = M.diff(common, incoming)
    conflict = {k:dict(label=M.describe(k),draft=mine[k],native=x) for k,x in theirs.items()
                if k in mine and not M.same(mine[k],x)}
    return {k:v for k,v in theirs.items() if k not in mine}, conflict


def _signed(state):
    return {**state,"live_revision":M.digest(state)}


def _require_pin(pin):
    need(type(pin) is str and re.fullmatch("[a-f0-9]{64}",pin),"缺少当前联动草稿摘要。")


def _basis(work, name, revision):
    _require_pin(revision)
    with C._current(work,name,revision,wait=LOCK_WAIT) as (seed,base,get,_):
        tag,doc = get()
        need(doc["kind"]=="network" and all(s["shape"]=="rectangle" and not s["equivalent"] for s in doc["segments"]),
             "当前支持真实矩形风网。报告等效断面仍按原有工作副本核对。")
        need(1<=len(doc["segments"])<=250,"每次接入 1 至 250 条风路。")
        return seed,base,tag,doc


class Room:
    def __init__(self, work, session, revision):
        self.work = work
        self.seed,self.base,self.tag,self.doc = _basis(work,session,revision)
        self.name,self.revision = session,revision
        self.root = self.seed.parent
        self.folder = S.local(self.root/"联动草稿")
        self.file = S.local(self.folder/(revision+".json"))
        self.gate = threading.RLock()
        self.cache = None
        self.states = deque(maxlen=4)
        self.index = {s["airway_id"]:s for s in self.doc["segments"]}
        yunxiu_air = self.doc["teaching"] and self.base.get("pin")==M.YUNXIU["yunxiu_air"][0]
        self.control_lesson = bool(yunxiu_air and {64,74,88,120} <= self.index.keys())
        self.external = frozenset(i for i,s in self.index.items() if
                                  (yunxiu_air and i in (239,240,241)) or s.get("role")=="external")
        self.spec = self.doc["spec"]
        self.fields = M.fields(self.spec)
        self.labels = {M.describe(k) for k in self.fields}
        self.empty = _signed(dict(schema=SCHEMA,session=session,revision=revision,seq=0,
                                  delta={},events=[],undo=[]))
        self.last_seen = self.empty
        self.last_verify = time.monotonic()

    def _stable(self):
        h = S._record(self.root)
        need(h["history"][-1]["sha256"]==self.revision and not os.path.lexists(self.root/S.MARK)
             and h["copies"]==h["history"][-1].get("working_hashes",h["copies"])
             and S.scan(self.root,h)==h["copies"], "已发布版本或工作副本发生变化。联动已暂停，请先核对。")

    def patch(self, spec, delta):
        need(type(delta) is dict and delta.keys()<=self.fields.keys(), "出现非联动字段。")
        for key in delta:
            if key.endswith(":control"):
                need(int(key.split(":")[1]) not in self.external,"不能在外部计算边界上布置通风设施。")
        return M.patch(self.base,spec,delta) if delta else spec

    def _history(self,state):
        def point(v):
            return type(v) is list and len(v)==3 and all(M.finite(n) for n in v)

        def scalar(v):
            return M.finite(v) and v>0

        def facility(v):
            return L.mod("vent_bridge").VC.valid(v)

        def values(d):
            return type(d) is dict and d.keys()<=self.fields.keys() and all(
                point(v) if k.startswith("node:") else facility(v) if k.endswith(":control")
                else scalar(v) for k,v in d.items())

        n = state["seq"]
        need(values(state["delta"]) and len(state["undo"])<=n and all(map(values,state["undo"])),
             "草稿字段或历史撤回值不符合当前模型。")
        trail = state["events"]
        need(len(trail)==min(n,MAX_TRAIL),"联动记录不连续。")
        start = n-len(trail)+1
        for seq,item in enumerate(trail,start):
            need(type(item) is dict and item.keys()=={"seq","source","time","changed","count","values"}
                 and type(item["seq"]) is int and item["seq"]==seq
                 and type(item["source"]) is str and item["source"] in ACTORS
                 and type(item["time"]) is str and len(item["time"])<=40
                 and type(item["count"]) is int and 1<=item["count"]<=len(self.fields)
                 and type(item["changed"]) is list and 0<len(item["changed"])<=len(self.index)
                 and all(type(i) is int and i in self.index for i in item["changed"])
                 and sorted(set(item["changed"]))==item["changed"]
                 and type(item["values"]) is list and len(item["values"])==min(8,item["count"]),
                 "联动事件与当前风网不一致。")
            moment = datetime.fromisoformat(item["time"])
            need(moment.tzinfo is not None,"联动时间缺少时区。")
            for val in item["values"]:
                need(type(val) is dict and val.keys()=={"field","before","after"}
                     and type(val["field"]) is str and val["field"] in self.labels
                     and ((facility(val["before"]) and facility(val["after"]) and val["before"]!=val["after"])
                          if val["field"].endswith("的通风设施") else
                          (point(val["before"]) and point(val["after"])) or
                          (scalar(val["before"]) and scalar(val["after"]))),
                     "联动前后值不符合当前风网。")

    def _read(self):
        if not os.path.lexists(self.file):
            need(not self.last_seen["seq"],"正在使用的联动记录已被移走。")
            return self.empty
        state = L.data(S.file(self.file,MAX_BYTES), MAX_BYTES)
        need(isinstance(state,dict) and state.keys()==self.empty.keys()
             and state["schema"]==SCHEMA and state["session"]==self.name and state["revision"]==self.revision
             and type(state["seq"]) is int and 0<state["seq"]<=2**52
             and type(state["delta"]) is dict
             and type(state["events"]) is list and 1<=len(state["events"])<=MAX_TRAIL
             and type(state["undo"]) is list and len(state["undo"])<=MAX_TRAIL
             and state["live_revision"]==M.digest({k:v for k,v in state.items() if k!="live_revision"}),
             "联动草稿格式或摘要与基准不符。")
        old = self.last_seen
        need(state["seq"]>old["seq"] or state["live_revision"]==old["live_revision"],
             "联动草稿回退或分叉。请先检查其他窗口。")
        if state["live_revision"]!=old["live_revision"]:
            self._history(state)
        self.last_seen = state
        return state

    def _resolve(self,state,*,remember=True):
        for pin,spec in self.states:
            if pin==state["live_revision"]:
                return spec
        spec = self.patch(self.spec,state["delta"])
        if remember:
            self.states.append((state["live_revision"],spec))
        return spec

    def snapshot(self, *, verify=False):
        with self.gate:
            with S.locked(self.root,wait=LOCK_WAIT):
                self._stable()
                state = self._read()
            # Full sealed-source checks on entry, mutations and periodic idle rechecks.
            if verify or time.monotonic()-self.last_verify>=10:
                _basis(self.work,self.name,self.revision)
                self.last_verify = time.monotonic()
            return state,self._resolve(state)

    def _store(self, state, spec, candidate, actor, undo):
        actual = M.diff(spec,candidate)
        if not actual:
            return state
        fields = M.fields(spec)
        event = dict(seq=state["seq"]+1,source=actor,time=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                     changed=changed_ids(candidate,actual),count=len(actual),
                     values=[dict(field=M.describe(k),before=fields[k],after=v) for k,v in list(actual.items())[:8]])
        new = _signed(dict(schema=SCHEMA,session=self.name,revision=self.revision,seq=event["seq"],
                           delta=M.diff(self.spec,candidate),events=(state["events"]+[event])[-MAX_TRAIL:],
                           undo=undo[-MAX_TRAIL:]))
        self._history(new)
        encoded = json.dumps(new,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode("utf8")
        need(len(encoded)<=MAX_BYTES,"草稿过大，请分步另建方案。")
        # Reject a failed geometric rebuild or independent solve before changing
        # the shared draft. Persist precisely the same canonical values we display.
        candidate = self.patch(self.spec,new["delta"])
        self.project(new,candidate)
        S.local(self.folder).mkdir(exist_ok=True)
        self._stable()
        need(self._read()["live_revision"]==state["live_revision"], "其他编辑器已更新草稿，本次未写入。")
        S.write(self.file,new)
        self.last_seen = new
        self.states.append((new["live_revision"],candidate))
        return new

    def _manual(self,spec,changes):
        need(type(changes) is list and all(type(k) is dict and k.get("field") in
             ("width_m","height_m","k_kg_m3","start_m","end_m") for k in changes),
             "请选择端点、实际矩形宽高或风阻摩擦系数。")
        return self.patch(spec,M.manual(self.doc,changes))

    def preview(self,live_revision,changes):
        """Rebuild the canonical candidate without publishing a draft revision or caching it."""
        _require_pin(live_revision)
        with self.gate, C._current(self.work,self.name,self.revision,wait=LOCK_WAIT):
            state = self._read()
            need(live_revision==state["live_revision"],"联动草稿已更新，请核对后重新预览。")
            spec = self._resolve(state,remember=False)
            candidate = self._manual(spec,changes)
            actual = M.diff(spec,candidate)
            # Mirror _store: keep the current draft on a no-op and drop sub-tolerance
            # differences from the published input before deriving geometry and flows.
            delta = M.diff(self.spec,candidate) if actual else state["delta"]
            model = self._model(self.patch(self.spec,delta),bool(delta))
            need(self._read()["live_revision"]==live_revision,"预览期间草稿已更新，请重新核对。")
            return dict(ok=True,preview=True,session=self.name,revision=self.revision,
                        live_revision=live_revision,model=model,affected=changed_ids(spec,actual),
                        count=len(actual),native_solver_verified=False,production_approval=False)

    def edit(self, live_revision, *, changes=None, actor="desk", native=None):
        _require_pin(live_revision)
        need(actor in ACTORS,"编辑来源无效。")
        with self.gate, C._current(self.work,self.name,self.revision,writing=True,wait=LOCK_WAIT) as (_,_,_,stable):
            state = self._read()
            need(live_revision==state["live_revision"],"联动草稿已更新，本次未覆盖。请核对后再改。")
            spec = self._resolve(state)
            undo = list(state["undo"])
            if actor=="undo":
                need(undo,"没有可撤回的联动修改。")
                candidate = self.patch(self.spec,undo.pop())
            else:
                undo.append(state["delta"])
                if actor=="reset":
                    candidate = self.spec
                elif actor in ("desk","mcp"):
                    candidate = self._manual(spec,changes)
                else:
                    candidate = self.patch(spec,native)
            stable()
            record = self._store(state,spec,candidate,actor,undo)
            return record,self._resolve(record)

    def publish(self, live_revision, new_session, reason=""):
        _require_pin(live_revision)
        need(L.single(new_session).name.casefold()!=self.name.casefold(),"请使用一个新的方案名。")
        need(isinstance(reason,str) and len(reason)<=256 and (not reason or reason.isprintable()),"请输入单行修改依据。")
        with self.gate, C._current(self.work,self.name,self.revision,writing=True,wait=LOCK_WAIT) as (seed,base,get,stable):
            tag,doc = get()
            state = self._read()
            need(state["live_revision"]==live_revision and state["delta"],"草稿已更新或与原版相同。")
            need(base["teaching"] or reason.strip(),"实际工程另建方案需要修改依据。")
            spec = self.patch(doc["spec"],state["delta"])
            need(M.diff(doc["spec"],spec),"联动草稿与基准相同。")
            def check():
                stable()
                need(self._read()["live_revision"]==live_revision,"草稿已经变化。")
            return C._branch(self.work,new_session,seed,base,tag,doc,spec,
                             reason.strip() or f"联动草稿第 {state['seq']} 步另建方案",check)

    def project(self,state,spec):
        if self.cache and self.cache[0]==state["live_revision"]:
            return self.cache[1]
        result = self._model(spec,bool(state["delta"]))
        result["live_revision"] = state["live_revision"]
        self.cache = state["live_revision"],result
        return result

    def _model(self,spec,dirty):
        """No CAD I/O. Keep published flow only if every original input is restored."""
        doc = self.doc
        if not dirty:
            rows,flow = S.display_segments(doc["segments"]),doc["flow_source"]
            check = None
        else:
            vent = L.mod("vent_bridge")
            metrics = vent.validate(spec,solve=any("control" in e for e in spec["airways"]))
            data,net,_ = M._geometry(self.seed,self.base,spec)
            edges = M.ways(spec)
            track = {M.shared._pair(line):line for line in data["segments"]}
            values,check = {},None
            if M.can_solve(self.base,spec,metrics):
                out = vent._script("solve-network").solve(spec)
                values = {row["id"]:row["flow_m3s"] for row in out["airways"]}
                M.check_observation(spec,values)
                check = {k:out[k] for k in ("max_flow_residual_m3s","max_passive_cycle_residual_pa")}
            flow = "independent" if values else "none"
            rows = []
            for item in net["airways"]:
                i = item["id"]
                prev = self.index[i]
                seg = track[M.shared._pair(item)]
                edge = edges[i]
                need((prev["start_node"],prev["end_node"])==(edge["from"],edge["to"])
                     and M.shared._pair(item)==M.shared._pair(prev), "草稿拓扑与源风网不一致。")
                # Match vent_placement.from_network even when the axis follows the invert.
                w,h = edge["width"]*500,edge["height"]*500
                low,high = (0.,2*h) if self.base["placement"]["axis_position"]=="floor_centre" else (-h,h)
                rows.append(dict(prev,start_m=seg["start"],end_m=seg["end"],length_m=seg["length_m"],
                    width_m=edge["width"],height_m=edge["height"],k_kg_m3=edge["k"],saved_m3s=None,
                    independent_m3s=values.get(i),mesh_area_m2=seg["normal_area_m2"],
                    vent_area_m2=item["area_m2"],u_axis=seg["u_axis"],v_axis=seg["v_axis"],
                    prism_m3=seg["prism_m3"],section_xy_mm=[[-w,low],[w,low],[w,high],[-w,high]],mine_error_m=None))
                M.mark_control(rows[-1],edge)
            need(len(rows)==len(self.index) and {s["airway_id"] for s in rows}==self.index.keys(),
                 "未能生成完整模型。")
        # A boundary in the pinned training network is not an excavated roadway.
        # Keep its calculation prism in the parameter document but draw it as an axis.
        rows = [dict(s,display_route=f"V{s['airway_id']:03d}",
                     role="external" if s["airway_id"] in self.external
                     else s.get("role","physical")) for s in rows]
        return dict(segments=rows,flow_source=flow,independent_check=check,crs=doc["crs"],
                      z_datum=doc["z_datum"],teaching=doc["teaching"],kind=doc["kind"],
                      name=doc["name"],axis_position=self.base["placement"]["axis_position"],control_lesson=self.control_lesson,
                      controls_available=bool(doc["kind"]=="network" and len(rows)<=250 and
                                              any(s.get("fixed_flow_m3s") is not None for s in rows)),
                      effective_length_m=math.fsum(s["length_m"] for s in rows))

    def describe(self, pair=None, *, since=None, airway_id=None, include=False):
        state,spec = pair if pair is not None else self.snapshot()
        need(type(include) is bool and (airway_id is None or
             type(airway_id) is int and airway_id in self.index),"请指定本模型内的风路编号。")
        if since is not None:
            _require_pin(since)
        same = since==state["live_revision"]
        result = dict(ok=True,session=self.name,revision=self.revision,live_revision=state["live_revision"],
                      seq=state["seq"],no=self.tag["no"],same=same,dirty=bool(state["delta"]),
                      source_sha256=self.tag["source_sha256"],
                      fields=len(state["delta"]),can_undo=bool(state["undo"]),
                      invalidates_saved=self.doc["flow_source"]=="saved" and bool(state["delta"]),
                      native_solver_verified=False,production_approval=False)
        if same:
            return result
        result.update(airways=len(self.index),nodes=len(spec["nodes"]),
                      affected=changed_ids(spec,state["delta"]),events=state["events"][-6:])
        result["control_count"] = sum("control" in e for e in spec["airways"])
        if include or airway_id is not None or result["control_count"]:
            model = self.project(state,spec)
            result["controls"] = [s["control"] for s in model["segments"] if "control" in s][:250]
            result["flow_source"] = model["flow_source"]
            if include:
                result["model"] = model
            if airway_id is not None:
                result["segment"] = next(r for r in model["segments"] if r["airway_id"]==airway_id)
        return result
