"""Background exchange between native *files* and a live draft.

One owner per session. No directory discovery or UI control. For every generated
editor copy remember the exact ancestor the editor actually saw. A later save
from an old open editor is a patch against that ancestor, never a replacement of
the newest network. Neither user input nor an earlier edition is overwritten.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import mine_link as L
from mine_link import need
import sync_live as R
import sync_model as M
import sync_store as S
import sync_native_files as F
import sync_live_resume as C
import sync_live_flows as Q

MODES = ("start", "start_sites", "stop", "resume", "review", "reconnect", "compare", "flows", "mark_flow", "clear_flow", "export_flows", "grade_flow", "flow_map", "export_map", "keep_draft", "keep_3dmine", "keep_ventsim")
MAX_EDITIONS = C.MAX_EDITIONS
IDLE = .35
STABLE = .45
LIMIT = C.LIMIT


def schemas(a, pin, sha, axis):
    return {"sync_live_files": a.tool("后台双向同步原生副本",
            "start 为本轮建立独立 3DS、VSM 可编辑副本和 3DP 查看件。保存后自动归并并产生下一组，"
            "start_sites 创建专用设施定位组，只能移动 Sites 的 POS 末点或 Icons 的同风路图标，保留发出时的 Notes 字段。"
            "不写入厂商窗口、不运行 F5、不覆盖旧件。仅本机已核对的 Ventsim 模板。"
            "同一连接用 sync_live_state 查看 files 和续期，120 秒无查询会暂停。其他连接仅能旁观进度。"
            "启动可加 airway_id 和 endpoint 在 3DS 高亮共点。resume 在同连接续接，stop 断开。"
            "flows 带已接收 VSM 的组号 edition，按草稿方向对照存档风量与独立试算，可选 airway_id 定位、offset 分页。"
            "在相同参数上改用 mark_flow 并传 ticket=flows.sha256 标记本连接参照。clear_flow 用参照 SHA 清除。"
            "flow_map 带 edition 和 ticket=flows.flow_sha256 读取完整的同向风量图，values 每行是风路号、起终点、存档值、参照值。"
            "明确要生成独立 3DMine 流向图时同样传入 edition、ticket，选 export_map。输出只供查看。"
            "明确需要导出时，以 export_flows、edition 和 ticket=flows.flow_sha256 生成本地整网核对表。"
            "在西翼练习用相同导出参数改为 grade_flow 可只读核对 V04 的两次保存。"
            "compare 带 edition 和可选 offset 分页核对任一组已保存输入与草稿的差异。"
            "重开后先 review 复核上组，再以同连接的 review.ticket 执行 reconnect 接回原组。冲突另用当前 files.ticket。",
            dict(pin, mode=a.string("控制方式", 16, enum=list(MODES)), ticket=sha, airway_id=axis,
                 edition=dict(type="integer",minimum=1,maximum=MAX_EDITIONS,description="对照第几组保存副本"),
                 offset=dict(type="integer",minimum=0,maximum=2000,description="对照结果起始项，默认从 0 开始"),
                 endpoint=a.string("高亮端点", 5, enum=["start","end"])),
            list(pin)+["mode"], writes=True)}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


_RUNNING = ("starting", "checking", "saving", "following", "conflict", "blocked")


def _try_lock(stream):
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _notice(room):
    return S.local(room.folder/(room.revision+".files.json"))


def _report(room, status, previous):
    """Owner only, once per state change. Never share edit tickets or paths."""
    latest = status.get("latest") or {}
    last = status.get("last") or {}
    value = dict(schema="mine-files/1", revision=room.revision,
                 live_revision=latest.get("live_revision"), phase=status["phase"],
                 editions=status["editions"], received=status["received"],
                 changed=last.get("changed", []), sources=last.get("sources", []))
    key = M.digest(value)
    if key == previous:
        return previous
    value["time"] = _now()
    try:
        S.write(_notice(room), dict(value, digest=M.digest(value)))
        return key
    except (OSError, ValueError, RuntimeError):
        # A display-only note may be unavailable, e.g. while held by another
        # reader. Never lose a save or repeat a commit to update this notice.
        return None


def observe(room):
    """Read-only progress from a different desktop or stdio connection."""
    if room is None:
        return None
    try:
        path = _notice(room)
        if not os.path.lexists(path):
            return None
        info = json.loads(S.file(path, 8192).read_bytes())
        need(type(info) is dict and info.keys() == {
            "schema", "revision", "live_revision", "phase", "editions", "received",
            "changed", "sources", "time", "digest"} and info.pop("digest") == M.digest(info)
            and info["schema"] == "mine-files/1" and info["revision"] == room.revision
            and info["phase"] in (*_RUNNING, "paused", "stopped")
            and type(info["time"]) is str and len(info["time"]) == 29
            and datetime.fromisoformat(info["time"]).tzinfo is not None
            and type(info["editions"]) is int and 0 <= info["editions"] <= MAX_EDITIONS
            and type(info["received"]) is int and 0 <= info["received"] <= 2**53-1
            and type(info["changed"]) is list and len(info["changed"]) <= len(room.index)
            and all(type(i) is int and i in room.index for i in info["changed"])
            and type(info["sources"]) is list and len(info["sources"]) <= 2
            and all(k in (*F.APPS, "draft") for k in info["sources"]), "状态回执有误。")
        if info["editions"] or info["live_revision"] is not None:
            R._require_pin(info["live_revision"])
        active = info["phase"] in _RUNNING
        if active:
            # A process killed during a transfer leaves its last record behind.
            # Never display that record as live after its OS lock is released.
            lock = S.file(room.folder/"native-pair.lock", 1)
            with lock.open("r+b") as stream:
                if _try_lock(stream):
                    active = False
                    info["phase"] = "disconnected"
        return dict(info, observer=True, elsewhere=active, active=False, background=True,
                    transport="saved_files", native_window_write=False, requires_save=True,
                    native_solver_verified=False, production_approval=False)
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError, RecursionError):
        return dict(phase="unreadable", observer=True, elsewhere=False, active=False)


@contextmanager
def reserve(room):
    """A crash releases the OS lock. Never hold the workspace mutex while idle."""
    folder = S.local(room.folder)
    folder.mkdir(exist_ok=True)
    path = S.local(folder/"native-pair.lock")
    try:
        with path.open("xb") as stream:
            stream.write(b"1")
    except FileExistsError:
        pass
    with S.file(path, 1).open("r+b") as stream:
        need(_try_lock(stream), "本会话已有后台同步，请回到原窗口查看或停止。")
        yield


def _merge(spec, submissions, policy=None):
    """Compare each writer's changed fields to its own acknowledged ancestor."""
    choices = defaultdict(list)
    current = M.fields(spec)
    for c, _, incoming in submissions:
        previous = M.fields(c.spec)
        edits = M.diff(c.spec, incoming)
        if getattr(c, "sites", False):
            F.P.check_target(c, spec, edits)
        for k, value in edits.items():
            choices[k].append(dict(app=c.app, token=c.token, base=previous[k], value=value))
    patch, conflicts = {}, []
    allowed = set(F.APPS)
    for k, proposals in choices.items():
        here = current[k]
        value = proposals[0]["value"]
        disagree = any(not M.same(p["value"], value) for p in proposals)
        diverged = any(not M.same(p["base"], here) and not M.same(p["value"], here)
                       for p in proposals)
        if disagree or diverged:
            conflicts.append(dict(field=M.describe(k), draft=here, proposals=proposals[:6]))
            values = {}
            for app in F.APPS:
                same = [p["value"] for p in proposals if p["app"] == app]
                if same and all(M.same(x, same[0]) for x in same):
                    values[app] = same[0]
            allowed.intersection_update(values)
            if policy not in values:
                continue
            value = values[policy]
        if not M.same(value, here):
            patch[k] = value
    return patch, conflicts, ["draft", *sorted(allowed)]


def _compare(pair, target, version, offset):
    """Compare the saved inputs an editor saw to the live draft, never quantities."""
    need(type(version) is int and 1 <= version <= pair.issued, "请指定本轮已有的副本组号。")
    need(type(offset) is int and 0 <= offset <= 2000, "对照起点无效。")
    counts, paths, rows = {}, {}, []
    for c in pair.copies[version*2-2:version*2]:
        paths[c.app] = c.path.relative_to(pair.room.work).as_posix()
        old = M.fields(c.spec)
        counts[c.app] = 0
        for key,value in M.diff(c.spec, target).items():
            node = key.startswith("node:")
            if c.app == F.MINE and not node and not (c.sites and key.endswith(":control")):
                # Positions in Sites are editable. Ordinary Axis contains no control layers.
                continue
            kind = "node" if node else key.split(":")[-1]
            counts[c.app] += 1
            rows.append((c.app, key, kind, old[key], value))
    need(offset == 0 or offset < len(rows), "对照范围已变化，请从首项重新核对。")
    changes = []
    for app,key,kind,old,value in rows[offset:offset+12]:
        ids = R.changed_ids(target, {key:value})
        changes.append(dict(app=app, field=M.describe(key), kind=kind, saved=old, draft=value,
                            airways=ids, unit={"k":"kg/m³","control":""}.get(kind,"m")))
    return dict(group=pair.home.name, version=version, token=pair.copies[2*version-1].token,
                editions=pair.issued, received=pair.accepted, head=pair.latest["token"],
                live_revision=pair.latest["live_revision"], files=paths,
                counts=counts, offset=offset, total=len(rows), rows=changes,
                next_offset=offset+12 if offset+12 < len(rows) else None,
                tokens=[c.token for c in pair.copies[::2]],
                source="saved_inputs", native_window_read=False, native_window_write=False,
                native_solver_verified=False, production_approval=False)


def _stamp(path):
    # A cheap wake-up hint only. Content digests, not mtimes, guard commits.
    s = S.local(path).stat(follow_symlinks=False)
    return s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino, getattr(s,"st_file_attributes",0)


class ReviewChanged(L.LinkError):
    """Stop before a new connection acts on an obsolete preview."""


class Pair:
    def __init__(self, room, pin, focus=(), *, sites=False):
        self.sites = sites
        self.room = room
        self.focus = tuple(focus)
        self.pin = pin
        self.copies = []
        self.home = None
        self.latest = None
        self.issued = self.volume = self.accepted = 0
        self.fingerprints = ()
        self.last_scan = 0.
        self.pending = self.rejected = None
        self.last = {}
        self.views = {}
        self.checkpoint = self.guard = self.flow_cache = self.flow_reference = None

    def review(self):
        """Decode offline saves without editing, publishing or starting a worker."""
        room = self.room
        state, spec = room.snapshot(verify=True)
        need(state["live_revision"] == self.pin, C.STALE)
        self.checkpoint.load(self, state)
        before = self._stamps()
        hashes = self._hashes()
        submissions, changes = [], []
        for idx, (c, digest) in enumerate(zip(self.copies, hashes)):
            if digest != c.sha:
                incoming = c.read(room, digest)
                submissions.append((c, digest, incoming))
                diff = M.diff(c.spec, incoming)
                changes.append(dict(version=idx//2+1, app=c.app, token=c.token, fields=len(diff),
                                    changed=R.changed_ids(incoming, diff)))
        delta, conflicts, choices = _merge(spec, submissions)
        if not conflicts:
            room.patch(spec, delta)
        need(before == self._stamps() and hashes == self._hashes() and self.checkpoint.current()
             and room.snapshot()[0]["live_revision"] == self.pin, C.STALE)
        self.guard = (self.pin, hashes)
        ticket = M.digest(["review", self.checkpoint.pin, self.pin, hashes])
        current = M.fields(spec)
        values = [dict(field=M.describe(k), before=current[k], after=v) for k,v in list(delta.items())[:8]]
        return dict(ticket=ticket, group=self.home.name, editions=self.issued, received=self.accepted, sites=self.sites,
                    live_revision=self.pin, last_time=self.last["time"], pending=len(submissions),
                    saves=changes[:8], fields=len(delta), changed=R.changed_ids(spec, delta), values=values,
                    conflicts=conflicts[:6], conflict_count=len(conflicts), choices=choices if conflicts else [],
                    draft_changed=self.latest["live_revision"] != self.pin,
                    native_window_write=False, native_solver_verified=False, production_approval=False)

    def _stamps(self):
        return tuple(_stamp(c.path) for c in self.copies) + tuple(_stamp(v) for v in self.views)

    def _hashes(self):
        for p, digest in self.views.items():
            need(L.sha(S.file(p)) == digest, "3DP 查看件发生变化，请保留修改，停止后新建同步。")
        return tuple(c.digest() for c in self.copies)

    def _brief(self, phase, **kw):
        return dict(phase=phase, editions=self.issued, received=self.accepted, latest=self.latest, sites=self.sites,
                    last=self.last, max_editions=MAX_EDITIONS, vent_editions=Q.editions(self),
                    latest_saved_inputs=[c.app for c in self.copies[-2:] if self.latest and
                                         self.latest["digests"][c.app] != c.sha], **kw)

    def _begin(self, state):
        need(state["live_revision"] == self.pin, "启动前联动草稿已更新，请刷新。")
        parent = S.local(self.room.folder/"后台双向")
        parent.mkdir(exist_ok=True, parents=True)
        self.home = S.local(parent/uuid.uuid4().hex[:12])
        self.home.mkdir()

    def tick(self, *, choice=None, stopping=lambda:False, force=False):
        room = self.room
        state, spec = room.snapshot()
        rev = state["live_revision"]
        if self.home is None:
            self._begin(state)
        elif not self.issued:
            need(rev == self.pin, "启动期间草稿变动，请停止后重新连接。")
        stamps = self._stamps()
        now = time.monotonic()
        update = not self.latest or self.latest["live_revision"] != rev
        if (not force and not update and choice is None and not self.pending and
                self.fingerprints == stamps and now - self.last_scan < 5):
            return self._brief("following")
        self.last_scan = now
        hashes = self._hashes()
        if self.guard and self.guard != (rev, hashes):
            raise ReviewChanged(C.STALE)
        changed = [(c, h) for c,h in zip(self.copies, hashes) if h != c.sha]
        if changed:
            if not self.pending or self.pending[0] != hashes:
                self.pending = hashes, now
                self.rejected = None
            if not force and now - self.pending[1] < STABLE:
                return self._brief("saving", changes=len(changed))
        else:
            self.pending = self.rejected = None
            if not update:
                self.fingerprints = stamps
                return self._brief("following")
        if self.rejected and self.rejected[:2] == (rev, hashes) and not force:
            return self._brief("blocked", message=self.rejected[2])
        started = self.pending[1] if changed else now
        submissions = []
        for c, digest in changed:
            try:
                incoming = c.read(room, digest)
            except (OSError, ValueError, RuntimeError, OverflowError, KeyError, EOFError, IndexError) as exc:
                # Incomplete files never advance an ancestor. Wait for a fresh
                # save; a transient file lock can be retried after the next scan.
                message = f"{c.path.name} · {_message(exc)}"
                if not isinstance(exc, OSError):
                    self.rejected = rev, hashes, message
                return self._brief("blocked", message=message)
            submissions.append((c, digest, incoming))
        delta, conflicts, choices = _merge(spec, submissions)
        if conflicts:
            ticket = M.digest([self.home.name, rev, hashes, conflicts])
            if not choice or choice[0] != ticket or choice[1] not in choices:
                return self._brief("conflict", ticket=ticket, choices=choices, conflicts=conflicts[:6],
                                   conflict_count=len(conflicts), live_revision=rev)
            delta, _, _ = _merge(spec, submissions, choice[1])
        need(not stopping(), "已停止。")
        candidate = room.patch(spec, delta)
        sources = sorted({c.app for c, _, _ in submissions})
        actor = sources[0] if len(sources) == 1 else "paired"
        issue = update or bool(delta) or bool(conflicts)
        if issue:
            need(self.issued < MAX_EDITIONS, "本轮副本达到上限，请检查当前版后重新连接。")
        # Always hold a fresh edition out of sight until all three independent
        # decoders, the input hashes and the draft compare-and-swap agree.
        with tempfile.TemporaryDirectory(dir=S.local(self.home), prefix=".build-") as tmp:
            if issue:
                stage = S.local(Path(tmp)/"data")
                stage.mkdir()
                copies, receipt = F.build(room, candidate, stage, focus=self.focus, **({"sites":True} if self.sites else {}))
                volume = sum(f.stat().st_size for f in stage.iterdir())
                need(self.volume + volume <= LIMIT, "本轮副本达到空间上限，请重新连接。")
                target = S.local(self.home/f"{self.issued+1:03d}-{receipt['token']}")
                need(not os.path.lexists(target), "副本目录已占用。")
            if stamps != self._stamps() or hashes != self._hashes() or stopping():
                return self._brief("saving")
            if self.checkpoint and not self.checkpoint.current():
                raise ReviewChanged(C.STALE)
            if delta:
                state, candidate = room.edit(rev, actor=actor, native=delta)
            else:
                need(room.snapshot(verify=True)[0]["live_revision"] == rev, "联动草稿已更新，正在复核。")
            if self.checkpoint:
                self.checkpoint.begin(self)
            if issue:
                paths = {k:(target/name).relative_to(room.work).as_posix()
                         for k,name in receipt["files"].items()}
                latest = dict(receipt, session=room.name, revision=room.revision, seq=state["seq"],
                              live_revision=state["live_revision"], files=paths, time=_now(), version=self.issued+1,
                              flow_source="zero_initial", native_solver_verified=False, production_approval=False)
                S.save(stage/"核对.json", latest)
                stage.rename(target)
                for c in copies:
                    c.path = target/c.path.name
                self.views[target/receipt["files"]["view"]] = receipt["digests"]["view"]
                self.copies.extend(copies)
                self.issued += 1
                self.volume += volume
                self.latest = latest
        for c, digest, incoming in submissions:
            c.spec, c.sha = incoming, digest
        self.accepted += len(submissions)
        self.pending = self.rejected = None
        self.flow_cache = None
        vent_tokens = {c.token for c,_,_ in submissions if c.app==F.VENT}
        self.last = dict(time=_now(), sources=sources or ["draft"], reads=len(submissions),
                         vent_saves=[i for i,c in enumerate(self.copies[1::2],1) if c.token in vent_tokens],
                         changed=R.changed_ids(candidate, delta), fields=len(delta),
                         conflict_choice=choice[1] if choice and conflicts else None,
                         elapsed_ms=round((time.monotonic()-started)*1000, 1))
        if self.checkpoint:
            self.checkpoint.commit(self, issue, submissions)
        # Force a full hash check immediately after publication. Saves arriving
        # between the guard and rename must not be hidden by a cached stamp.
        self.fingerprints = ()
        return self._brief("following")


def _message(exc):
    text = str(exc).splitlines()
    if isinstance(exc, (L.LinkError, ValueError, RuntimeError)) and text:
        return text[0][:220]
    return "副本无法读取或正在写入，请检查后重新保存。"


class Service:
    """Connection-scoped worker, renewed only by explicit status calls."""
    def __init__(self, room, pin, lease=120, focus=(), *, sites=False):
        self.room, self.pin, self.lease = room, pin, lease
        self.pair = Pair(room, pin, focus, sites=sites)
        self.pair.checkpoint = C.Checkpoint(room)
        self.gate = threading.RLock()
        self.cycle = threading.Lock()
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.worker = None
        self.status = dict(phase="off")
        self.choice = None
        self.deadline = 0.

    def review(self):
        with reserve(self.room):
            return self.pair.review()

    def active(self):
        return bool(self.worker and self.worker.is_alive())

    def start(self, *, resume=False):
        with self.gate:
            need(not self.active(), "后台同步已在运行。")
            need(not resume or self.status.get("can_resume"), "没有可续接的后台同步。")
            need(self.pair.checkpoint.current(), C.STALE)
            self.pair.flow_reference = self.pair.flow_cache = None
            self.stop_event.clear()
            self.wake.clear()
            self.choice = None
            self.deadline = time.monotonic() + self.lease
            self.status = self.pair._brief("starting")
            self.worker = threading.Thread(target=self._run, daemon=True, name="mine-native-files")
            self.worker.start()

    def stop(self):
        self.stop_event.set()
        self.wake.set()
        if self.worker:
            self.worker.join(timeout=10)
            need(not self.active(), "正在完成已开始的写入，请稍后再次停止。")

    def info(self, *, touch=True):
        with self.gate:
            if touch and self.active() and not self._stopping() and self.status["phase"] not in ("paused","stopped"):
                self.deadline = time.monotonic() + self.lease
            return dict(deepcopy(self.status), active=self.active(), lease_seconds=self.lease,
                        background=True, transport="saved_files", native_window_write=False,
                        requires_save=True, native_solver_verified=False, production_approval=False)

    def resolve(self, ticket, policy):
        with self.gate:
            need(self.active() and self.status["phase"] == "conflict" and
                 ticket == self.status["ticket"] and policy in self.status["choices"],
                 "冲突已更新或方向有歧义，请复核。")
            self.choice = (ticket, policy)
            self.status = self.pair._brief("checking")
            self.wake.set()

    @contextmanager
    def publishing(self, pin):
        """Close the debounce/polling gap before branching the displayed draft."""
        with self.cycle:
            status = self.info(touch=False)
            pair = self.pair
            need(status["active"] and status["phase"] == "following" and
                 status["latest"]["live_revision"] == pin and not self._stopping(),
                 "后台副本尚未跟上当前草稿，请检查保存和冲突状态。")
            need(pair.checkpoint.current(), C.STALE)
            before = pair._stamps()
            need(pair._hashes() == tuple(c.sha for c in pair.copies)
                 and pair._stamps() == before and not self._stopping(),
                 "检测到尚未归并的保存，请稍后核对。")
            yield

    def compare(self, pin, version, offset):
        with self.publishing(pin):
            state, spec = self.room.snapshot(verify=True)
            need(state["live_revision"] == pin, C.STALE)
            result = _compare(self.pair, spec, version, offset)
            need(self.room.snapshot()[0]["live_revision"] == pin and not self._stopping(), C.STALE)
            return result

    def flows(self, pin, version, offset=None, axis=None, *, mode="flows", ticket=None):
        with self.publishing(pin):
            state, spec = self.room.snapshot(verify=True)
            need(state["live_revision"] == pin, C.STALE)
            pair = self.pair
            import sync_flow_report as report
            full = mode in ("export_flows","grade_flow","flow_map","export_map")
            result = Q.page(pair, spec, version, offset, axis, full=full)
            reference = Q.reference(pair, spec, result, "flows" if full else mode,
                                    None if full else ticket)
            def guard():
                before = pair._stamps()
                need(pair._hashes() == tuple(c.sha for c in pair.copies) and pair._stamps() == before
                     and pair.checkpoint.current() and self.room.snapshot()[0]["live_revision"] == pin
                     and not self._stopping(), "核对期间草稿或存档发生变化，请待保存完成后重试。")
            if result["file_checks_passed"]:
                result["flow_sha256"] = report.signature(pair, result, reference)
            if full:
                need(ticket and ticket==result.get("flow_sha256"), "风量或参照已有更新，请重新核对。")
                if mode=="grade_flow":
                    import sync_controls
                    grade = sync_controls.grade_saves(self.room,spec,reference,result)
                    guard()
                    return grade
                if mode in ("flow_map","export_map"):
                    import sync_flow_map as chart
                    if mode=="flow_map":
                        layer = chart.overlay(pair,spec,result)
                        guard()
                        return layer
                    parts,index = chart.drawing(pair,spec,result)
                    saved = report.export(self.room.work,report.report(pair,spec,result),guard,drawing=parts)
                    return dict(saved,physical=index["physical"],controls=index["controls"],
                                boundaries=index["excluded_boundaries"],native_window_write=False)
                return report.export(self.room.work, report.report(pair, spec, result), guard)
            result["west_practice"] = self.room.control_lesson
            guard()
            pair.flow_reference = reference
            return result

    def _stopping(self):
        return self.stop_event.is_set() or time.monotonic() >= self.deadline

    def _run(self):
        try:
            with reserve(self.room):
                need(self.pair.checkpoint.current(), C.STALE)
                reported = _report(self.room, self.status, None)
                while not self._stopping():
                    with self.gate:
                        choice, self.choice = self.choice, None
                    try:
                        with self.cycle:
                            result = self.pair.tick(choice=choice, stopping=self._stopping)
                            if result["phase"] in ("following", "conflict"):
                                self.pair.guard = None
                    except ReviewChanged:
                        raise
                    except S.SessionBusy:
                        result = self.pair._brief("checking")
                    except Exception as exc:
                        if self.pair.checkpoint.incomplete:
                            raise
                        result = self.pair._brief("blocked", message=_message(exc))
                    with self.gate:
                        self.status = result
                    reported = _report(self.room, result, reported)
                    self.wake.wait(IDLE if result["phase"] != "blocked" else 1)
                    self.wake.clear()
                ended = "stopped" if self.stop_event.is_set() else "paused"
                with self.gate:
                    self.status = self.pair._brief(ended, can_resume=bool(self.pair.latest and not self.pair.guard and
                                                               self.pair.checkpoint.current()))
                _report(self.room, self.status, reported)
        except Exception as exc:
            with self.gate:
                self.status = self.pair._brief("error", message=_message(exc),
                                               can_resume=bool(self.pair.latest and not self.pair.guard and
                                                               self.pair.checkpoint.current()))
        finally:
            with self.cycle:
                self.pair.flow_reference = self.pair.flow_cache = None
