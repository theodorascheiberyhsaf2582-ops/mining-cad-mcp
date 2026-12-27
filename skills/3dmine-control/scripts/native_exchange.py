"""Create working copies outside sealed batches, then compare fixed, separately returned files.

The MCP process does not inject keys, execute macros or infer licence or UI state from EXE hashes.
"""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

import mine_link as link
from mine_link import need
from project_inputs import EXCHANGE_RUNS, EXCHANGE_SEAL, SEALS

VERSION = "mine-native-exchange/1"
RUN = r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{12}$"
HINT, VENT = "hintcad", "ventsim"
ENTRY = {HINT:"road.jdw", VENT:"initial.vsm"}
OUTPUT = {HINT:"imported.jd", VENT:"F5.vsm"}
REOPEN = "Reopen.vsm"
REOPEN_TOL = 1.e-5
STOPS = {
    HINT: {
        "lock_missing": "纬地未检测到软件锁。停止导入，待正式授权可用后重开 2014 宿主。",
        "startup_failed": "纬地未能启动，检查 R2014 入口和授权。工具栏出现不代表导入成功。",
        "import_failed": "导入报错，记录命令行及出错记录号，复查 JDW 的起桩和北东顺序。"},
    VENT: {
        "viewer": "关于显示 Viewer 或查看器。当前无法验收原厂 F5。需要支持风流模拟的授权。",
        "save_unavailable": "本轮未能另存。保留原厂状态、收敛提示和风量截图，另行报告文件缺失。禁止拿旧存档或回放件补位。",
        "elevation_review": "地表标高与环境参数待核实。确认实测地表和矿区高程基准后再算，不把最高风路直接当地表。",
        "no_result": "未观察到新的风量或解算完成提示。不要将零初值或回放件当作厂家重算结果。",
        "not_converged": "原厂报告错误或未收敛，须查边界、连通性和工况。即使已保存也不通过。"}}
STEPS = {
    HINT: [
        "从纬地三维道路CAD系统(R2014)进入新的测试项目。未检测到软件锁或不能正常启动时停止。",
        "在数据 → 交点坐标导入/导出（JDZB_IN）选择副本 road.jdw。按北、东和米制起桩核对首中末点。",
        "使用导入为交点数据，指定本轮 imported.jd。新项目管理器中添加该 JD 并重开，核对主线平面。",
        "如需曲线参数则记录所缺条件。不得代填半径、缓和段或断链。用 hint_native_check 复核。"],
    VENT: [
        "仅用离线模型。检查帮助 → 关于及 Run → Airflows、File → Save As 的实际可用性。查看器停止。",
        "打开本轮 initial.vsm。文件初值为零，但打开时可能自动解算。分开记录自动结果和 F5。空屏时先按 End 再按 Home。",
        "核对标题、风路数、边界和绘图区焦点后按 F5，记录原厂初始化、警告、迭代次数及分流量。出现地表提示按已确认标高处理。",
        "再查另存为菜单，F12 另存本轮 F5.vsm，不覆盖输入。重开后可再 F12 另存为同目录的 Reopen.vsm。调用 vent_f5_check 对照。另存不可用则记 save_unavailable。"]}


def _root(work, run_id):
    need(isinstance(run_id, str) and re.fullmatch(RUN, run_id), "请使用准备步骤给出的原始 run_id。")
    folder = link.api().local(link.folder(work) / EXCHANGE_RUNS)
    need(not folder.exists() or (folder.is_dir() and
         not any(os.path.lexists(folder / n) for n in SEALS)), "原生联动目录与现有成果冲突。")
    return link.api().local(folder / run_id)


def _sources(work, kind, batch, digest):
    need(kind in ENTRY and isinstance(digest, str) and re.fullmatch(link.HASH, digest),
         "请提供原联动批次独立保存的 SHA-256。")
    root, meta, code = link._verified(work, batch, digest, kind=kind)
    files = meta["files"]
    if kind == HINT:
        prefix = "hintcad/"
        names = ["road.jdw", "road.sta", "road.zdm"]
        names.extend(n for n in ("road.dmx", "road.hdm") if prefix+n in files)
    else:
        dirs = [p for p in ("ventsim/", "ventsim/model/") if p+"initial.vsm" in files]
        need(len(dirs) == 1 and meta["results"][VENT].get("initial_verified") is True,
             "需要已回读的零初值批次。缺设计依据、模板或只有报告时无法准备 F5。")
        prefix, names = dirs[0], ["network.json", "initial.vsm"]
    a = link.api()
    sources = {}
    hashes = {}
    for name in names:
        key = prefix+name
        need(key in files, "初始文件集不完整。")
        sources[name] = a.regular(root/key, (64 if name.endswith(".vsm") else 16)*1024**2)
        hashes[name] = files[key]["sha256"]
        need(link.sha(sources[name]) == hashes[name], "原始文件已变化，请重新核对批次。")
    spec = None
    if kind == HINT:
        summary = link.mod("hint_return").controls(sources["road.jdw"])
    else:
        spec = link.data(sources["network.json"], 16*1024**2)
        summary = link.mod("vent_bridge").f5_input(spec, sources["initial.vsm"])
    need(summary["source_sha256"] == hashes[ENTRY[kind]] and link.sha(root/link.MANIFEST) == code,
         "核对时批次或入口文件已变化。")
    return sources, hashes, summary, spec


def _verify_copies(folder, sources, hashes):
    for name, path in sources.items():
        need(link.sha(link.api().regular(path, 64*1024**2)) == hashes[name] ==
             link.sha(link.api().regular(folder/name, 64*1024**2)),
             "输入副本或原批次被改动。请保留现场并重新建一轮，不能用已覆盖的初值作为证据。")


def prepare(work, kind, batch, expected_sha256):
    sources, hashes, summary, _ = _sources(work, kind, batch, expected_sha256)
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:12]
    target = _root(work, run_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    need(target == _root(work, run_id) and not os.path.lexists(target), "任务目录已存在或发生变化。")
    record = dict(schema=VERSION, kind=kind, batch=batch, run_id=run_id, created_utc=now.isoformat(),
                  batch_sha256=expected_sha256.lower(), inputs=hashes, output=OUTPUT[kind])
    with TemporaryDirectory(dir=target.parent, prefix=".working-") as temp:
        part = Path(temp)/"job"
        part.mkdir()
        for name, src in sources.items():
            with (part/name).open("xb") as sink:
                sink.write(src.read_bytes())
        link.save(part/EXCHANGE_SEAL, record)
        pin = link.sha(part/EXCHANGE_SEAL)
        _verify_copies(part, sources, hashes)
        need(target == _root(work, run_id) and not os.path.lexists(target), "任务位置冲突。")
        part.rename(target)
    return dict(ok=True, status="prepared", kind=kind, batch=batch, run_id=run_id, task_sha256=pin,
                batch_sha256=record["batch_sha256"], inputs=hashes, folder=str(target),
                entry=str(target/ENTRY[kind]), save_as=str(target/OUTPUT[kind]), summary=summary,
                **(dict(reopen_as=str(target/REOPEN)) if kind==VENT else {}),
                steps=STEPS[kind], native_verified=False, ui_started=False, license_checked=False,
                note="已核对批次并建立独立副本。请把 run_id 及 task_sha256 保存到任务目录之外。")


def _has_reopen(folder):
    return os.path.lexists(folder/REOPEN)


def _verify_reopen(folder, second):
    """Also pin absence. An extra save cannot appear during a single-file acceptance."""
    path=folder/REOPEN
    need(_has_reopen(folder)==bool(second) and
         (not second or link.sha(link.api().regular(path,64*1024**2))==second["sha256"]),
         "重开对照件已变化，请重新核对本轮两份存档。")


def _reopen(spec, folder, first):
    """Optional second file, never a replacement for F5.vsm or proof of a UI action."""
    if not _has_reopen(folder):
        return None
    path=link.api().regular(folder/REOPEN,64*1024**2)
    second=link.mod("vent_bridge").f5_compare(spec, folder/ENTRY[VENT], path)
    digest=link.sha(path)
    need(second["return_sha256"]==digest and first["source_sha256"]==second["source_sha256"],
         "重开对照件或初值正在变化。")
    out=dict(sha256=digest, same_bytes=digest==first["return_sha256"], ok=False,
             native_reopen_verified=False, tolerance_m3s=REOPEN_TOL, status=second["status"])
    if not second["ok"] or second["surface_changed"]:
        out["note"]="重开对照件的地表条件发生变化。" if second["surface_changed"] else "重开对照未通过。"+second["note"]
        return out
    by_id={r["id"]:r for r in second["flows"]}
    need(len(by_id)==len(first["flows"]) and all(x["id"] in by_id for x in first["flows"]),
         "两份存档的风路编号不一致。")
    for row in first["flows"]:
        other=by_id[row["id"]]
        row.update(reopened_m3s=other["saved_m3s"],reopened_file_axis_reversed=other["file_axis_reversed"],
                   reopen_delta_m3s=other["saved_m3s"]-row["saved_m3s"])
    worst=max(first["flows"],key=lambda r:abs(r["reopen_delta_m3s"]))
    drift=abs(worst["reopen_delta_m3s"])
    passed=drift<=REOPEN_TOL
    identical=out["same_bytes"]
    out.update(status="identical_bytes" if identical else "values_match" if passed else "quantity_changed",
               ok=passed, airways=len(by_id), reversed_airways=second["reversed_airways"],
               max_id=worst["id"], max_delta_m3s=drift,
               note="两份文件逐字节相同，不能作为两次独立保存的证据。" if identical else
                    "按设计方向核对两份存档，风量差在本轮教学容差内。文件本身不能证明重开操作。" if passed else
                    f"两次存档的最大风量差为 {drift:.6g} m³/s，超过 {REOPEN_TOL:g} m³/s。请检查 V{worst['id']:03d} 的工况和重开后的计算。")
    return out


def check(work, kind, run_id, task_sha256, observation="unknown"):
    need(kind in ENTRY and observation in (*STOPS[kind], "unknown", "reopened"), "实机观察状态不适用。")
    folder = _root(work, run_id)
    a = link.api()
    receipt = a.regular(folder/EXCHANGE_SEAL, 16*1024)
    pin = link.sha(receipt)
    need(task_sha256 and link.match(pin, task_sha256), "复测任务与独立留存的摘要不符。")
    job = link.data(receipt, 16*1024)
    need(job.get("schema") == VERSION and job.get("run_id") == run_id and job.get("kind") == kind and
         job.get("output") == OUTPUT[kind], "任务类型、版本或编号不符。")
    sources, hashes, summary, spec = _sources(work, kind, job["batch"], job["batch_sha256"])
    need(hashes == job["inputs"] and link.sha(receipt) == pin, "复测任务或输入指纹发生变化。")
    _verify_copies(folder, sources, hashes)
    returned = a.local(folder/OUTPUT[kind])
    exists = os.path.lexists(returned)
    result = dict(ok=False, status="awaiting_return", batch=job["batch"], batch_sha256=job["batch_sha256"],
                  run_id=run_id, task_sha256=pin, kind=kind, observation=observation, scope="file_only",
                  return_found=exists, return_path=str(returned), native_verified=False, native_solver_verified=False,
                  production_approval=False, file_checks_passed=False, summary=summary,
                  note="等待本轮指定的另存回件。观察状态仅作记录，不能单独证明操作完成。")
    if observation in STOPS[kind]:
        result.update(status="blocked_"+observation, note=STOPS[kind][observation])
        return result
    if not exists:
        return result
    returned = a.regular(returned, (16 if kind == HINT else 64)*1024**2)
    if kind == HINT:
        details = link.mod("hint_return").compare(folder/"road.jdw", returned)
    else:
        details = link.mod("vent_bridge").f5_compare(spec, folder/"initial.vsm", returned)
        if details["ok"]:
            pair=_reopen(spec,folder,details)
            result.update(reopen=pair,reopen_as=str(folder/REOPEN),native_reopen_verified=False)
            if pair and not pair["ok"]:
                details.update(ok=False,file_checks_passed=False,status="reopen_review",note=pair["note"])
            _verify_reopen(folder,pair)
    _verify_copies(folder, sources, hashes)
    need(link.sha(a.regular(returned)) == details["return_sha256"] and link.sha(receipt) == pin,
         "核对过程中回件或任务已变动。")
    ok = details["ok"]
    status = "file_checks_passed" if ok else details.get("status", "jd_review")
    result.update(ok=ok, status=status, details=details, file_checks_passed=ok, return_sha256=details["return_sha256"],
                  note="仅确认所查文件字段。请单独留存程序版本、实际操作、提示及重开读数。" if ok else details["note"])
    return result
