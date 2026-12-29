"""Scoped native SolidCraft desktop adapter. One private document per connection.

The adapter never attaches to an arbitrary running document. No desktop inputs,
persistent listeners owned by the workbench or global application settings.
"""
from __future__ import annotations

from copy import deepcopy
import socket
import subprocess
import threading
import time
import uuid

import mine_link as L
from mine_link import need
import sync_live as R
import sync_model as M
import sync_store as S


def modules():
    L.mod("drift_solid")
    import solid_live,live_document,live_sections
    return solid_live,live_document,live_sections


def present(exc):
    if isinstance(exc,(ValueError,RuntimeError)):
        return str(exc).replace("\r"," ").replace("\n"," ")[:300]
    return "无法继续核对原生文档。请检查窗口是否打开，以及对应的模型和版本。"


class Pair:
    """One signed common ancestor and two independent edit counters."""
    def __init__(self, room, document, start, cancelled=None):
        self.cancelled = cancelled or (lambda:False)
        self.room,self.doc = room,document
        self.record,self.common = start
        self.incoming,self.problem,self.decision = None,None,None
        self.epoch = uuid.uuid4().hex
        self.rounds = self.pushed = self.pulled = 0
        self.direction = "initial"
        self.ms = 0

    def _ready(self):
        need(not self.cancelled(),"联动已经停止。")
        need(not self.doc.changed(),"核对期间原生参数又有变化。请续接原窗口重新核对。")

    def _merge(self, state, spec, policy):
        add, conflict = R.merge(self.common,spec,self.incoming)
        if conflict:
            # A decision may apply only to this exact pair of heads.
            ticket = M.digest([self.epoch,state["live_revision"],self.doc.rev,conflict])
            self.problem = dict(ticket=ticket,conflicts=list(conflict.values())[:10],count=len(conflict))
            if not policy or ticket!=policy[0]:
                return None
            if policy[1]=="native":
                add.update({k:p["native"] for k,p in conflict.items()})
            else:
                need(policy[1]=="draft","未知的冲突选择。")
        if add:
            self._ready()
            state,spec = self.room.edit(state["live_revision"],native=add,actor="solidcraft")
        return state,spec,len(add)

    def tick(self, policy=None):
        t = time.monotonic()
        state,spec = self.room.snapshot()
        need(not self.cancelled(),"联动已经停止。")
        changed = self.doc.changed()
        if not changed and self.incoming is None and state["live_revision"]==self.record["live_revision"]:
            return False
        if changed:
            self.incoming,_ = self.doc.sample(self.common,self.room.patch)
        native = self.common if self.incoming is None else self.incoming
        result = self._merge(state,spec,policy) if self.incoming is not None else (state,spec,0)
        if not result:
            return False
        state,spec,count = result
        self.problem = None
        if M.diff(native,spec):
            need(self.room.snapshot()[0]["live_revision"]==state["live_revision"],"联动草稿在推送前再次更新。")
            self._ready()
            sent = self.doc.write(native,spec)
        else:
            sent = 0
        self.common,self.record,self.incoming = spec,state,None
        self.rounds += 1
        self.pulled += count
        self.pushed += sent
        self.direction = "both" if count and sent else "pull" if count else "push" if sent else "same"
        self.ms = round(1000*(time.monotonic()-t))
        return True

    def summary(self):
        return dict(phase="conflict" if self.problem else "following",
                    live_revision=self.record["live_revision"],seq=self.record["seq"],
                    document_revision=self.doc.rev,geometry=self.doc.proof,
                    conflict=self.problem,cycles=self.rounds,direction=self.direction,
                    pushed=self.pushed,pulled=self.pulled,ms=self.ms)


def reserve():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as peer:
        peer.bind(("127.0.0.1",0))
        return peer.getsockname()[1]


class Solid:
    def __init__(self, room, pin, *, lease=120):
        self.room = room
        self.starting = room.snapshot(verify=True)
        need(self.starting[0]["live_revision"]==pin,"草稿已变更，请刷新后连接。")
        self.lock = threading.Lock()
        self.exit = threading.Event()
        self.lease,self.ping = lease,time.monotonic()
        self.state = dict(phase="building",session=room.name,revision=room.revision,
                          live_revision=pin,saved=False,mode="solidcraft_mcp")
        self.choice = None
        # Identity stays in this process, never in a request, status file or tool argument.
        self.session = None
        self.restart_pin = None
        self.worker = threading.Thread(name="SolidCraft-live",target=self._run,daemon=True)

    def start(self):
        self.worker.start()

    def change(self, **values):
        with self.lock:
            self.state.update(values)

    def info(self, *, touch=True):
        with self.lock:
            if touch:
                self.ping=time.monotonic()
            state = deepcopy(self.state)
            state["can_resume"] = bool(self.session and not self.worker.is_alive()
                    and state["phase"] in ("paused","stopped") and self.session[0].poll() is None)
            return state

    def resume(self, pin):
        """Only the original worker owner may return to the exact same process and tab."""
        need(self.info(touch=False)["can_resume"],"没有可以续接的原窗口。请核对专用文档。")
        need(self.room.snapshot(verify=True)[0]["live_revision"]==pin,"草稿已变化，请重新核对。")
        with self.lock:
            need(not self.worker.is_alive() and self.session[0].poll() is None,
                 "原生窗口已关闭或联动尚未停止。")
            self.restart_pin = pin
            self.ping = time.monotonic()
            self.choice = None
            self.exit.clear()
            self.state.update(phase="resuming",note="",conflict=None)
            self.worker = threading.Thread(name="SolidCraft-resume",target=self._run,daemon=True)
            self.worker.start()

    def resolve(self, ticket, choice):
        with self.lock:
            need(self.state["phase"]=="conflict" and ticket==self.state["conflict"]["ticket"]
                 and choice in ("draft","native"),"冲突版本已变更，请重新查看。")
            self.choice = (ticket,choice)
            self.state["phase"]="resolving"

    def stop(self):
        self.exit.set()
        if self.worker.is_alive():
            self.change(phase="stopping")
            self.worker.join(timeout=1)
        if not self.worker.is_alive():
            self.change(phase="stopped")

    def _run(self):
        try:
            if self.restart_pin is None:
                self._link()
            else:
                self._resume()
        except (Exception,SystemExit) as e:
            if not self.exit.is_set():
                self.change(phase="paused",note=present(e))
        finally:
            if self.exit.is_set():
                self.change(phase="stopped")

    def _link(self):
        sc,live,sections = modules()
        state,spec = self.starting
        folder = S.local(self.room.folder)
        folder.mkdir(exist_ok=True)
        sub = S.local(folder/("SC-"+uuid.uuid4().hex[:12]))
        sub.mkdir()
        exe = sc.verified(sub).with_name("solidcraft.exe")
        chart = sections.Chart.from_model(self.room.doc,uuid.uuid4().hex[:16].upper(),
                                          placement=self.room.base["placement"])
        path,proof = live.build(sub,"Mine-"+chart.stamp,chart,spec)
        self.change(phase="opening",model=str(path),initial=proof)
        if self.exit.is_set():
            return
        need(self.room.snapshot(verify=True)[0]["live_revision"]==state["live_revision"],
             "建立联动副本时草稿已变更，请按最新版本重新连接。")
        port = reserve()
        # Official local bridge. Token discovery and authentication stay with SolidCraft.
        app = subprocess.Popen([exe,"--control",str(port),path],cwd=exe.parent,
                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        with sc.Client(sub,port=port,timeout=22) as client:
            doc = live.Document(client,path,chart)
            deadline=time.monotonic()+45
            while not self.exit.wait(.35):
                try:
                    doc.identify()
                    break
                except sc.CadError:
                    need(app.poll() is None and time.monotonic()<deadline,
                         "未能连接本轮 SolidCraft 标签。不会改动其他窗口。")
            if self.exit.is_set():
                return
            doc.sample(spec,None,baseline=True)
            pair = Pair(self.room,doc,self.starting,self.exit.is_set)
            self.session = app,sub,port,pair
            self._follow(pair, app)

    def _resume(self):
        sc,live,_ = modules()
        app,sub,port,pair = self.session
        need(app.poll() is None,"原生窗口已关闭，未连接其他实例。")
        previous = pair.doc
        need(previous.identity is not None and S.local(sub)==sub and
             S.local(previous.path).parent==sub,"上次连接的文档位置不可核对。")
        with sc.Client(sub,port=port,timeout=22) as client:
            doc = live.Document(client,previous.path,previous.chart)
            doc.identity = previous.identity
            # Even if the revision counter is unchanged we need a fresh structural read.
            incoming,_ = doc.sample(pair.common,self.room.patch)
            need(app.poll() is None and not self.exit.is_set(),"原生窗口已经退出或联动已停止。")
            need(self.room.snapshot(verify=True)[0]["live_revision"]==self.restart_pin,
                 "续接时草稿又有变化，请按最新草稿重新核对。")
            pair.epoch = uuid.uuid4().hex
            pair.doc,pair.incoming,pair.problem = doc,incoming,None
            pair.tick()
            self.change(resumes=self.state.get("resumes",0)+1)
            self._follow(pair,app)

    def _follow(self, pair, app):
        self.change(**pair.summary(),note="")
        checked = time.monotonic()
        blocked = None
        action = None
        while not self.exit.wait(.38):
            with self.lock:
                if self.choice is not None:
                    action,self.choice = self.choice,None
                expired = self.lease and time.monotonic()-self.ping>self.lease
            if expired:
                self.exit.set()
                return
            need(app.poll() is None,"原生窗口已关闭。联动副本和草稿均保留。")
            try:
                if time.monotonic()-checked>=3:
                    pair.doc.identify()
                    checked=time.monotonic()
                pair.tick(action)
            except S.SessionBusy:
                # Re-read both revisions after contention. A choice still requires its
                # exact original conflict ticket. Never replay a native write.
                now = time.monotonic()
                if blocked is None:
                    blocked = now
                if now - blocked > 8:
                    raise
                self.change(phase="waiting",note="其他窗口正在提交。将重新核对两端，未覆盖改动。")
                continue
            action = blocked = None
            self.change(**pair.summary(),note="")
