"""Pinned Ventsim round-trips for a single published, clean workbench revision.

No native UI is driven here. A successful receipt establishes a saved file and
its relationship to the current model, never a key press or engine convergence.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import math
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

import mine_link as L
from mine_link import need
import native_exchange as X
import sync_model as M
import sync_scenarios as C
import sync_store as S

FORMAT = "mine-sync-f5/1"
RESULT = X.OUTPUT[X.VENT]
STOPS = X.STOPS[X.VENT]
INITIAL = "initial.vsm"
NET = "network.json"


def _source(seed, tag, doc):
    need(doc["kind"] == "network" and doc["components"]["ventsim"] and
         doc["metrics"]["fixed_branches"] and doc["metrics"]["cycles"] and
         doc["flow_source"] in ("independent", "saved"), "请选择带明确边界和独立试算的闭合通风会话。")
    need("surface_elevation_m" in doc["spec"], "地表标高未声明，先核对地表依据并补齐条件。")
    root = seed.parent
    head = S._record(root)
    path, receipt = S.receipt(root, head, tag["no"])
    need(tag["revision"] == M.digest(receipt), "来源版本已变化。")
    files = {key: S.file(path / "ventsim/model" / key) for key in (NET, INITIAL)}
    hashes = {key: receipt["files"]["ventsim/model/"+key] for key in files}
    need(all(L.sha(p) == hashes[k] for k, p in files.items()) and L.data(files[NET]) == doc["spec"],
         "封存零初值、输入条件或回执不一致。")
    summary = L.mod("vent_bridge").f5_input(doc["spec"], files[INITIAL])
    surface = summary["stored_surface_m"]
    need(summary["source_sha256"] == hashes[INITIAL] and M.finite(surface) and
         math.isclose(surface, doc["spec"]["surface_elevation_m"], rel_tol=1.e-8, abs_tol=1.e-5),
         "初值文件中的地表标高和显式条件不符。")
    return files, hashes, summary


def _binding(tag):
    return {k: tag[k] for k in ("session", "no", "revision", "source_sha256")}


def _status(folder, pin, job, summary):
    return dict(schema=FORMAT, status="prepared", ok=True, **job["origin"], run_id=job["run_id"],
                task_sha256=pin, summary=summary, folder=str(folder), entry=str(folder / INITIAL),
                save_as=str(folder / RESULT), reopen_as=str(folder / X.REOPEN), native_reopen_verified=False,
                steps=X.STEPS[X.VENT], scope="file_only", ui_started=False,
                native_verified=False, native_solver_verified=False, production_approval=False,
                license_checked=False, convergence_verified=False, file_checks_passed=False,
                note="已建立独立零初值副本。请另存任务编号及摘要，实机操作与回件核对分开记录。")


def prepare(work, session, revision):
    with C._current(work, session, revision) as (seed, _, read, stable):
        tag, doc = read()
        files, hashes, summary = _source(seed, tag, doc)
        now = datetime.now(timezone.utc)
        run_id = now.strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:12]
        dest = X._root(work, run_id)
        dest.parent.mkdir(exist_ok=True, parents=True)
        need(X._root(work, run_id) == dest and not os.path.lexists(dest), "复测路径已占用。")
        job = dict(schema=FORMAT, kind=X.VENT, origin=_binding(tag), run_id=run_id, inputs=hashes,
                   output=RESULT, created_utc=now.isoformat())
        with TemporaryDirectory(dir=dest.parent, prefix=".air-") as temp:
            tmp = Path(temp)/"job"
            tmp.mkdir()
            for name, p in files.items():
                with (tmp/name).open("xb") as dst:
                    dst.write(p.read_bytes())
            S.save(tmp/X.EXCHANGE_SEAL, job)
            pin = L.sha(tmp/X.EXCHANGE_SEAL)
            X._verify_copies(tmp, files, hashes)
            stable()
            S.version(seed.parent, S._record(seed.parent))
            need(X._root(work, run_id) == dest and not os.path.lexists(dest), "复测目录发生变化。")
            tmp.rename(dest)
        result = _status(dest, pin, job, summary)
        # This is a convenience copy for reopening the panel, never an alternative verification path.
        try:
            folder = _receipts(work)
            folder.mkdir(exist_ok=True, parents=True)
            note = S.local(folder / (run_id+".json"))
            S.save(note, {k: result[k] for k in ("session", "revision", "run_id", "task_sha256")})
            result["receipt"] = str(note)
        except (OSError, ValueError):
            result["note"] += " 另存便查凭据未成功，务必保留本次任务编号和摘要。"
        return result


def _receipts(work):
    return S.local(L.folder(work) / "工作台导出" / "风量复测")


def recent(work, session, revision):
    with C._current(work, session, revision) as (seed, _, read, _):
        tag, doc = read()
        _, hashes, summary = _source(seed, tag, doc)
        folder = _receipts(work)
        found = []
        if folder.is_dir():
            for p in sorted(folder.glob("*.json"), reverse=True):
                if not re.fullmatch(X.RUN, p.stem):
                    continue
                try:
                    ref = L.data(S.file(p, 4096), 4096)
                    if not (isinstance(ref, dict) and ref.get("session") == session and
                            ref.get("revision") == revision and ref.get("run_id") == p.stem):
                        continue
                    path, pin, job = _job(work, p.stem, ref["task_sha256"], tag, hashes)
                    found.append(dict(run_id=p.stem, task_sha256=pin, created_utc=job["created_utc"],
                                      folder=str(path), exists=os.path.lexists(path / RESULT),
                                      has_reopen=X._has_reopen(path),reopen_as=str(path/X.REOPEN)))
                    if len(found) == 20:
                        break
                except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError):
                    continue
        return dict(summary=summary, tasks=sorted(found, key=lambda r: r["created_utc"], reverse=True),
                    steps=X.STEPS[X.VENT], session=session, revision=revision)


def _job(work, run_id, task_sha256, tag, hashes):
    folder = X._root(work, run_id)
    path = S.file(folder/X.EXCHANGE_SEAL, 16*1024)
    pin = L.sha(path)
    need(isinstance(task_sha256, str) and re.fullmatch(L.HASH, task_sha256) and
         L.match(pin, task_sha256), "复测任务与独立保存的摘要不符。")
    job = L.data(path, 16*1024)
    need(job.get("schema") == FORMAT and job.get("kind") == X.VENT and job.get("run_id") == run_id and
         job.get("output") == RESULT and job.get("origin") == _binding(tag) and
         hashes == job.get("inputs") and pin == L.sha(path), "复测任务与当前会话或版次不符。")
    return folder, pin, job


def _compare(doc, root, obj, path, observation):
    obj.update(ok=False, status="awaiting_return", observation=observation, return_found=os.path.lexists(path),
               note="等待另存到本轮 F5.vsm。切勿以独立试算件或其他任务回件代替。")
    if observation in STOPS:
        obj.update(status="blocked_"+observation, note=STOPS[observation])
        return
    if not obj["return_found"]:
        return
    vent = L.mod("vent_bridge")
    file = S.file(path)
    details = vent.f5_compare(doc["spec"], file.parent/INITIAL, file)
    pin = L.sha(file)
    need(pin == details["return_sha256"] and details["source_sha256"] == obj["summary"]["source_sha256"],
         "初值或回件在检查中变化。")
    status, passed = details["status"], bool(details["ok"])
    note = details["note"]
    obj["return_sha256"] = pin
    if passed:
        info, _ = vent.read(file, complete=True)
        need(info["sha256"] == pin, "回件读取中发生变化。")
        head = S._record(root)
        S._vent_history(root, head, info)
        if info["payload_sha256"] == head["history"][-1].get("vent_payload_sha256"):
            status, passed, note = "already_current", False, "与本版已保存的 VSM 内容相同，无需重复接收。"
        elif details["surface_changed"] or details["surface_needs_review"]:
            status, passed, note = "elevation_review", False, STOPS["elevation_review"]
    if passed:
        second = X._reopen(doc["spec"],file.parent,details)
        obj["reopen"] = second
        if second and not second["ok"]:
            status, passed, note = "reopen_review", False, second["note"]
    rows = details.get("flows", [])
    references = {r["airway_id"]: r["independent_m3s"] for r in doc["segments"]}
    for row in rows:
        q = references[row["id"]]
        row.update(independent_m3s=q, delta_m3s=row["saved_m3s"] - q)
    obj.update(status=status, file_checks_passed=passed, ok=passed, note=note,
               reversed_airways=details.get("reversed_airways", []), flows=rows,
               max_delta_m3s=max((abs(row["delta_m3s"]) for row in rows), default=None),
               max_passive_pressure_error_pa=details.get("max_passive_pressure_error_pa"),
               pressure_review=details.get("pressure_review", []), resistance_review=details.get("resistance_review", []))
    if passed:
        proof = [FORMAT, obj["revision"], obj["task_sha256"], pin, observation, rows]
        if second:proof.append(second)
        obj["review_sha256"] = M.digest(proof)
        obj["note"] = "文件核对通过。可另存为联用新版，按原设计轴向显示。不能据此认定原生 F5、收敛或重开。"


@contextmanager
def _checked(work, session, revision, run_id, task_sha256, observation, *, writing=False):
    need(observation in (*STOPS, "unknown", "reopened"), "请选择受支持的观察状态。")
    with C._current(work, session, revision, writing=writing) as (seed, base, read, stable):
        tag, doc = read()
        files, hashes, summary = _source(seed, tag, doc)
        folder, pin, job = _job(work, run_id, task_sha256, tag, hashes)
        X._verify_copies(folder, files, hashes)
        data = _status(folder, pin, job, summary)
        path = S.local(folder/RESULT)
        _compare(doc, seed.parent, data, path, observation)

        def verify():
            stable()
            S.version(seed.parent, S._record(seed.parent))
            S.source(seed.parent, S._record(seed.parent))
            _job(work, run_id, pin, tag, hashes)
            X._verify_copies(folder, files, hashes)
            if "reopen" in data:
                X._verify_reopen(folder,data["reopen"])
            if data.get("return_sha256"):
                need(L.sha(S.file(path)) == data["return_sha256"], "另存回件已更新，请重新核对。")
            stable()
        verify()
        yield data, seed.parent, base, path, verify


def check(work, session, revision, run_id, task_sha256, observation="unknown"):
    with _checked(work, session, revision, run_id, task_sha256, observation) as (result, *_):
        return result


def accept(work, session, revision, run_id, task_sha256, review_sha256, observation="unknown", reason=""):
    need(isinstance(reason, str) and len(reason) <= 256 and (not reason or reason.isprintable()),
         "说明限单行 256 字。")
    with _checked(work, session, revision, run_id, task_sha256, observation, writing=True) as ctx:
        data, root, base, path, verify = ctx
        need(data["ok"] and data.get("review_sha256") == review_sha256,
             "回件未通过或已变化，请重新核对存档。")
        need(base["teaching"] or reason.strip(), "实际项目接收读数请注明依据。")
        head = S._record(root)
        last = S.version(root, head)
        raw = S.file(path).read_bytes()
        need(sha256(raw).hexdigest() == data["return_sha256"], "读取存档时内容变化。")
        proof = {k: data[k] for k in ("run_id", "task_sha256", "return_sha256", "review_sha256", "revision",
                                      "observation", "scope", "native_solver_verified", "convergence_verified",
                                      "max_delta_m3s", "reversed_airways")}
        if data.get("reopen"):
            proof["reopen"] = data["reopen"]
        prepared = S._put_revision(root, head, base, last[1]["spec"], "ventsim",
                                   reason.strip() or "核对通风存档 · "+run_id, {}, last=last,
                                   observation=raw, air_receipt=proof)
        new, _, fresh = prepared
        flow = {row["id"]: row["saved_m3s"] for row in data["flows"]}
        need(fresh["flow_source"] == "saved" and fresh["geometry_sha256"] == last[1]["geometry_sha256"] and
             new["copies"]["ventsim"] == data["return_sha256"] and
             all(M.same(flow[r["airway_id"]], r["saved_m3s"]) for r in fresh["segments"]),
             "重建几何或风量与已核回件不符。")
        verify()
        S._commit(root, head, head["copies"], prepared)
        return S.status(work, session, verify=True)
