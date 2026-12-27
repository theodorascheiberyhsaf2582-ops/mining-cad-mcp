"""On-demand reconnect for the last saved-files group, scoped to one sealed revision.

No path, model, native result or Python object is deserialized from an editor.
Rebuild every name from the session, the edition number and two bounded tokens.
A record is a local integrity check, not authentication or a source of authority.
"""
from __future__ import annotations

from datetime import datetime
import json
import os
import re
import uuid

import mine_link as L
from mine_link import need
import sync_model as M
import sync_native_files as F
import sync_store as S

SCHEMA = "mine-file-group/1"
MAX_RECORD = 32 * 1024**2
MAX_RECEIPT = 2 * 1024**2
MAX_EDITIONS = 96
LIMIT = 512 * 1024**2
INVALID = "上组接续记录不完整或不属于本版。保留原副本，请核对后新建一组。"
STALE = "上组记录或副本已变化，请重新复核上组。"


def _path(room):
    return S.local(room.folder/(room.revision+".files-resume.json"))


def available(room):
    try:
        return room is not None and os.path.lexists(_path(room))
    except (OSError, ValueError, RuntimeError):
        return False


def _hex(value, size=64, *, upper=False):
    chars = "[0-9A-F]" if upper else "[0-9a-f]"
    return type(value) is str and len(value) == size and re.fullmatch(chars+"+", value)


def _integer(value, limit=2**53-1):
    return type(value) is int and 0 <= value <= limit


def _delta(room, spec):
    return {k:v for k,v in M.fields(spec).items() if v != room.fields[k]}


def _read_receipt(pair, row, number, last_seq, state):
    room, token = pair.room, row["token"]
    folder = S.local(pair.home/f"{number:03d}-{token}")
    src = S.file(folder/"核对.json", MAX_RECEIPT)
    need(L.sha(src) == row["receipt"], "上组核对单发生变化，请检查原文件。")
    rec = L.data(src, MAX_RECEIPT)
    sites = rec.get("sites", False)
    need(type(sites) is bool and (number==1 or sites==pair.sites), INVALID)
    pair.sites = sites
    names = F.names(token, sites)
    paths = {k:S.local(folder/name) for k,name in names.items()}
    expected = {k:p.relative_to(room.work).as_posix() for k,p in paths.items()}
    need(L.sha(src) == row["receipt"] and rec.get("session") == room.name
         and rec.get("revision") == room.revision and rec.get("token") == token
         and rec.get("files") == expected and rec.get("version") == number
         and rec.get("airways") == len(room.index) and rec.get("focus") == sorted(pair.focus)
         and rec.get("boundaries") == sorted(room.external)
         and rec.get("solids") == len(room.index)-len(room.external)
         and rec.get("native_solver_verified") is False and rec.get("production_approval") is False
         and rec.get("flow_source") == "zero_initial"
         and _integer(rec.get("seq"), state["seq"]) and rec["seq"] >= last_seq
         and _hex(rec.get("live_revision"))
         and (rec["seq"] != state["seq"] or rec["live_revision"] == state["live_revision"])
         and type(rec.get("digests")) is dict and rec["digests"].keys() == names.keys()
         and all(_hex(x) for x in rec["digests"].values()), INVALID)
    pair.views[paths["view"]] = rec["digests"]["view"]
    return paths, rec


class Checkpoint:
    """Called only while holding the single-writer lock for this session."""
    def __init__(self, room):
        self.room = room
        self.rows = []
        self.pin = None
        self.incomplete = False

    def current(self):
        if self.incomplete:
            return False
        if self.pin is None:
            return True
        try:
            return L.sha(S.file(_path(self.room), MAX_RECORD)) == self.pin
        except (OSError, ValueError, RuntimeError):
            return False

    def begin(self, pair):
        # If interrupted between draft commit and publication, never silently
        # fall back to an older set of ancestors or claim the files were read.
        need(self.current(), STALE)
        S.write(_path(self.room), dict(schema=SCHEMA, group=pair.home.name, phase="writing"))
        self.incomplete = True

    def commit(self, pair, issue, submissions):
        room = self.room
        if issue:
            a,b = pair.copies[-2:]
            receipt = S.file(a.path.parent/"核对.json", MAX_RECEIPT)
            self.rows.append(dict(token=a.token, receipt=L.sha(receipt), issued=_delta(room, a.spec),
                                  ids=[key.hex for key,i in sorted(b.identity.items(), key=lambda t:t[1])],
                                  tables=b.tables, saved={}))
        by_token = {row["token"]:row for row in self.rows}
        for c, digest, spec in submissions:
            by_token[c.token]["saved"][c.app] = dict(sha=digest, delta=_delta(room, spec))
        record = dict(schema=SCHEMA, session=room.name, revision=room.revision,
                      group=pair.home.name, focus=sorted(pair.focus), editions=self.rows,
                      received=pair.accepted, volume=pair.volume, time=pair.last["time"])
        record["digest"] = M.digest(record)
        need(len(json.dumps(record, ensure_ascii=False, separators=(",",":")).encode("utf8")) <= MAX_RECORD,
             "上组记录已达空间上限，请保留原件并新建一组。")
        path = _path(room)
        S.write(path, record)
        self.pin = L.sha(S.file(path, MAX_RECORD))
        self.incomplete = False

    def load(self, pair, state):
        """Recreate editor-specific baselines. Validate pending saves separately."""
        room = self.room
        need(available(room), "本版还没有接续记录。请先开启后台同步并生成首组副本。")
        path = S.file(_path(room), MAX_RECORD)
        self.pin = L.sha(path)
        obj = L.data(path, MAX_RECORD)
        need(obj.get("phase") != "writing", "上次在发布中中断。保留原副本，请核对草稿后新建一组。")
        need(obj.keys() == {"schema","session","revision","group","focus","editions","received",
                            "volume","time","digest"} and obj.pop("digest") == M.digest(obj)
             and obj["schema"] == SCHEMA and obj["session"] == room.name and obj["revision"] == room.revision
             and _hex(obj["group"], 12) and _integer(obj["received"]) and _integer(obj["volume"], LIMIT)
             and type(obj["time"]) is str and len(obj["time"]) == 29
             and datetime.fromisoformat(obj["time"]).tzinfo is not None
             and type(obj["focus"]) is list and len(obj["focus"]) <= len(room.index)
             and all(type(i) is int and i in room.index for i in obj["focus"])
             and obj["focus"] == sorted(set(obj["focus"]))
             and type(obj["editions"]) is list and 1 <= len(obj["editions"]) <= MAX_EDITIONS, INVALID)
        pair.home = S.local(room.folder/"后台双向"/obj["group"])
        pair.focus = tuple(obj["focus"])
        pair.volume, pair.accepted = obj["volume"], obj["received"]
        cache, seen = {}, set()

        def spec(delta):
            key = M.digest(delta)
            if key not in cache:
                cache[key] = room.patch(room.spec, delta)
            return cache[key]

        seq, saved = 0, 0
        uids = sorted(room.index)
        for number, row in enumerate(obj["editions"], 1):
            need(type(row) is dict and row.keys() == {"token","issued","receipt","ids","tables","saved"}
                 and _hex(row["token"], 12, upper=True) and row["token"] not in seen
                 and _hex(row["receipt"]) and _hex(row["tables"])
                 and type(row["ids"]) is list and len(row["ids"]) == len(uids)
                 and all(_hex(x, 32) and int(x, 16) for x in row["ids"])
                 and len(set(row["ids"])) == len(uids) and type(row["saved"]) is dict
                 and row["saved"].keys() <= set(F.APPS), INVALID)
            seen.add(row["token"])
            paths, rec = _read_receipt(pair, row, number, seq, state)
            seq = rec["seq"]
            issued = spec(row["issued"])
            controls = {e["id"]:dict(e["control"]) for e in issued["airways"] if "control" in e}
            need(rec.get("control_count") == len(controls), INVALID)
            for app in F.APPS:
                sha, ancestor = rec["digests"][app], issued
                if app in row["saved"]:
                    d = row["saved"][app]
                    need(type(d) is dict and d.keys() == {"sha","delta"} and _hex(d["sha"]), INVALID)
                    sha, ancestor = d["sha"], spec(d["delta"])
                    saved += 1
                c = F.Copy(app, paths[app], row["token"], sha, ancestor, sites=pair.sites)
                if pair.sites:
                    c.issued_controls = controls
                    # A position editor never certifies an altered centre line or a new device.
                    delta = M.diff(issued, ancestor)
                    F.P.check_target(c, issued, delta)
                if app == F.VENT:
                    c.identity = {uuid.UUID(hex=x):i for x,i in zip(row["ids"], uids)}
                    c.tables, c.issued_controls = row["tables"], controls
                pair.copies.append(c)
            pair.issued, pair.latest = number, rec
        need(0 < pair.volume <= LIMIT and saved <= pair.accepted and self.current(), INVALID)
        self.rows = obj["editions"]
        pair.last = dict(time=obj["time"], reads=0, sources=[], changed=[], fields=0,
                         conflict_choice=None, elapsed_ms=0., reconnected=True)
