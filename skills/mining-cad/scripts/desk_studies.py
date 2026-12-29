"""Local report desk. Only explicit work files, indexed runs and fixed teaching data."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import threading
import time

import desk_linxi
import mine_link as L
from mine_link import need
import mine_mcp as api
import native_flow
import native_project
import native_view
import project_inputs
import report_chain as chain
import sync_store as S

RECORD = r"\d{8}-\d{6}-[a-f0-9]{10}\.json"


def record(work, key):
    need(type(key) == str and re.fullmatch(RECORD, key), "请选择有效的最近记录。")
    item = L.data(chain.shelf(work)/key, 4096)
    need(item["schema"] == "mine-study-index/1" and
         item["reached"] in ("project", "batch", "session") and
         item["stage"] in ("native_ready", "native_pending", "needs_inputs"), "记录版本无效。")
    L.single(item["project"])
    for k in ("baseline_sha256", "input_sha256", "native_sha256", "batch_sha256", "revision"):
        if k in ("baseline_sha256", "input_sha256") or item.get(k) is not None:
            need(re.fullmatch(L.HASH, item[k]), "缺少记录版本。")
    need(item.get("teaching") in (True, False) and type(item.get("created")) == str, "记录不完整。")
    for name in ("batch","session"):
        if name in item:
            L.single(item[name])
    return item


def recent(work):
    root = chain.shelf(work)
    rows = []
    if root.is_dir():
        keys = sorted((f.name for f in root.iterdir() if re.fullmatch(RECORD, f.name)), reverse=True)
        for key in keys[:80]:
            try:
                item = record(work, key)
                rows.append(dict(key=key, **{k:item[k] for k in
                       ("created","project","stage","reached","teaching")}))
            except (OSError, KeyError, ValueError, TypeError):
                continue
            if len(rows) == 20:
                break
    return dict(rows=rows)


def report(work, *, project=None, key=None, baseline_sha256=None, offset=0, index_stamp=None):
    need(type(offset) == int and 0 <= offset <= 1000000, "复核页码无效。")
    need(bool(project) != bool(key), "请指定项目名或最近记录。")
    ref = record(work, key) if key else {}
    if index_stamp is not None:
        need(ref and type(index_stamp) is str and S.M.digest(ref)==index_stamp, "报告记录已更新，请先刷新。")
    if ref:
        project = ref["project"]
        baseline_sha256 = ref["baseline_sha256"]
    need(baseline_sha256 is None or (type(baseline_sha256) == str and re.fullmatch(L.HASH,baseline_sha256)),
         "报告摘要无效。")
    p, check = L._source(work, project, baseline_sha256)
    info = native_flow.review(p, check["baseline_sha256"], ref.get("native_sha256"), offset=offset, limit=12)
    need(info["ok"], "报告或原生版本变化，请核实交接文件。")
    answer = dict(ok=True, project=p.name, report=chain._short_review(info), reached="project",
                  notes=[], record=key, production_approval=False, native_solver_verified=False)
    if info.get("native"):
        answer["plan"] = L.mod("mining_suite").plan(work, p.name)
    if "batch" in ref:
        try:
            folder, meta, pin = L._verified(work, ref["batch"], ref["batch_sha256"])
            need(meta["project"] == p.name and meta["baseline_sha256"] == check["baseline_sha256"] and
                 meta.get("native_sha256") == ref.get("native_sha256"), "原联用批次来源已变化。")
            data = L._response(folder, meta, pin)
            data.update(pinned=True, scene=meta.get("scene"), scope=meta.get("suite",{}).get("scope",[]))
            answer.update(linked=chain._short_link(data), reached="batch")
        except (OSError, TypeError, ValueError, KeyError, RuntimeError):
            answer["notes"].append("原联用批次无法复核，当前只显示报告。")
    if "session" in ref and "linked" in answer:
        try:
            state = S.status(work,ref["session"],verify=True,include=False)
            need(state["source"] == ref["batch"] and state["source_sha256"] == ref["batch_sha256"],
                 "会话来源不同。")
            answer.update(session={k:state[k] for k in ("session","no","revision","metrics",
                        "components","working","state","flow_source")}, reached="session")
            if state["revision"] != ref["revision"]:
                answer["notes"].append("联用会话已有新版，报告及联用批次仍对应建模时的原版。")
        except (OSError, TypeError, ValueError, KeyError, RuntimeError):
            answer["notes"].append("原会话无法复核，请检查实时联用目录。")
    if index_stamp is not None:
        need(S.M.digest(record(work,key))==index_stamp, "报告记录已更新，请先刷新。")
    return answer


def _model(work, project, baseline_sha256, native_sha256, scene, *, preview=False):
    need(all(isinstance(s,str) and re.fullmatch(L.HASH,s) for s in (baseline_sha256,native_sha256)),
         "请先复查报告和原生件。")
    p = api.local(L.folder(work)/L.single(project))
    api.project_files(p)
    bundle = native_project.verify(p,baseline_sha256,native_sha256)
    manifest = native_view._manifest(bundle)
    labels = {r["key"]:r["title"] for r in manifest["scenes"]}
    if "blocks" in labels and "overview" in labels:
        labels = dict(overlay="井巷与原块叠合", **labels)
    if preview:
        scene = 'overlay' if 'overlay' in labels else 'overview'
    need(scene in labels, "该原生场景不在核对清单中。")
    sources = ["overview","blocks"] if scene == "overlay" else [scene]
    layers, pins = {}, {}
    totals = dict(lines=0, points=0, meshes=0, vertices=0, faces=0)
    for key in sources:
        pins[key], model = native_view._source(p,key,manifest)
        closed = set(model.closures)
        def group(row):
            totals["vertices"] += len(row.vertices)
            need(totals["vertices"] <= 360000 and totals["faces"] <= 540000 and
                 len(layers) <= 1600, "场景较大，请分专题查看，或用 H 版打开完整成果。")
            return layers.setdefault((key,row.layer),dict(scene=key,layer=row.layer,paths=[],solids=[]))
        for i,s in enumerate(model.strings,1):
            group(s)["paths"].append([i in closed,s.vertices])
            totals["points" if len(s.vertices)==1 else "lines"] += 1
        for mesh in model.meshes:
            totals["faces"] += len(mesh.faces)
            group(mesh)["solids"].append([mesh.vertices,mesh.faces])
            totals["meshes"] += 1
    need(totals["vertices"] > 0, "该场景没有图元。")
    if preview:
        return dict(layers=list(layers.values()), **totals)
    import scene_evidence
    evidence = scene_evidence.attach(p,baseline_sha256,list(layers.values()))
    return dict(schema="mine-study-scene/1", scene=scene, project=project, title=labels[scene], evidence=evidence,
                menu=[dict(key=k,label=v) for k,v in labels.items()], sources=pins,
                native_sha256=native_sha256, baseline_sha256=baseline_sha256,
                teaching=bundle["teaching"], totals=totals, layers=list(layers.values()))


def _copy_selected(work, role, selected):
    many = role in project_inputs.MANY
    need(1 <= len(selected) <= (12 if many else 1), "所选文件数不符合该用途。")
    exts = (".docx",) if role == "air_word" else (".json",) if role in (*project_inputs.SPECIAL, "vent_settings") else project_inputs.READABLE
    originals = []
    for selected_file in selected:
        p = api.regular(api.fixed(selected_file))
        api.relative(p.name,single=True)
        need(p.suffix.lower() in exts, "所选文件类型与资料用途不符。")
        originals.append(p)
    need(len({p.name.casefold() for p in originals}) == len(originals) and
         sum(p.stat().st_size for p in originals) <= 256 * 1024**2, "请选择不同名文件，合计不超过 256 MiB。")
    if all(p.is_relative_to(work) for p in originals):
        return [api.relative(p.relative_to(work).as_posix()).as_posix() for p in originals]
    def write(folder):
        for original in originals:
            pin = L.sha(original)
            with original.open("rb") as src, (folder/original.name).open("xb") as dest:
                shutil.copyfileobj(src,dest)
            need(pin == L.sha(api.regular(original)) == L.sha(api.regular(folder/original.name)),
                 "选择的原件在复制过程中有变化。")
        return [p.name for p in originals]
    return chain.publish(work,"导入",write)


def choose(work, role):
    need(role in (*project_inputs.ROLES,"vent_settings","air_word"), "请选择资料用途。")
    import tkinter as tk
    from tkinter import filedialog
    json_file = role in (*project_inputs.SPECIAL,"vent_settings")
    parent = tk.Tk()
    try:
        parent.withdraw()
        many = role in project_inputs.MANY
        selector = filedialog.askopenfilenames if many else filedialog.askopenfilename
        chosen = selector(parent=parent,title="导入"+project_inputs.ROLES.get(role,"通风补充表" if role=="air_word" else "风路条件")+" · 外部资料将复制到工作台资料",
                          filetypes=[("Word 通风补充表","*.docx") if role=="air_word" else ("JSON 条件","*.json") if json_file else
                                     ("报告与附表","*.docx *.xlsx *.pdf *.txt *.csv *.tsv")])
    finally:
        parent.destroy()
    return dict(paths=_copy_selected(work,role,chosen if many else [chosen]) if chosen else [])



def show_folder(work, *, project, baseline_sha256, kind, native_sha256=None, batch=None, batch_sha256=None):
    need(type(baseline_sha256) == str and re.fullmatch(L.HASH,baseline_sha256), "缺少报告版本。")
    path, _ = L._source(work,project,baseline_sha256)
    if kind == "linked":
        need(type(batch_sha256) == str and re.fullmatch(L.HASH,batch_sha256), "缺少批次版本。")
        path, meta, _ = L._verified(work, batch, batch_sha256)
        need(meta["project"] == project and meta["baseline_sha256"] == baseline_sha256, "批次来源不符。")
    elif kind == "native":
        need(type(native_sha256) == str and re.fullmatch(L.HASH,native_sha256), "缺少原生版本。")
        result = native_project.verify(path, baseline_sha256, native_sha256)
        need(result["ok"], "原生清单需要复查。")
        path = Path(result["folder"])
    else:
        need(kind == "report", "只能打开对应成果目录。")
    need(api.local(path).is_relative_to(work) and path.is_dir(), "目录不在当前工作区。")
    os.startfile(path,"explore")
    return dict(ok=True)


class Studies:
    """Keep long-running local jobs off the WebView request thread. No job may change its workspace."""
    def __init__(self, work, desktop):
        self.work = work
        self.desktop = desktop
        self.key = self.blob = self.job = None
        self.lock = threading.Lock()

    def active(self):
        with self.lock:
            return bool(self.job and not self.job["done"])

    def launch(self, args):
        api.arguments(chain.BUILD, args, chain.schemas(api))
        with self.lock:
            need(not self.job or self.job["done"], "当前已有建模任务，请先查看进度。")
            state = dict(ticket=secrets.token_urlsafe(24), done=False, project=args["project"],
                         step="排队准备", since=time.monotonic())
            self.job = state
        def progress(text):
            with self.lock:
                state["step"] = text
        def execute():
            try:
                value = chain.build(self.work, args, progress=progress)
                ending = dict(result=value, step="处理结束")
            except (Exception, SystemExit) as exc:
                known = isinstance(exc,(api.Problem,L.LinkError))
                ending = dict(error=str(exc)[:300] if known else
                    "报告任务未完整完成。请按项目名复查已保留的目录，核对资料与设计映射。", step="未完成")
            with self.lock:
                state.update(ending, done=True)
        try:
            threading.Thread(target=execute, name="MineReportBuild", daemon=False).start()
        except BaseException:
            with self.lock:
                self.job = None
            raise
        return dict(ticket=state["ticket"],project=state["project"])

    def poll(self, ticket=None):
        with self.lock:
            current = self.job
            if ticket is None:
                return {} if current is None else dict(ticket=current["ticket"], done=current["done"],
                                                       project=current["project"])
            need(current and ticket == current["ticket"], "请重新载入当前任务。")
            return dict({k:v for k,v in current.items() if k!="since"},
                        seconds=round(time.monotonic()-current["since"]))

    def open_scene(self, **args):
        model = _model(self.work, **args)
        raw = json.dumps(model,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf8")
        need(len(raw) <= 64 * 1024**2, "场景过大，请分专题查看。")
        self.blob = gzip.compress(raw,compresslevel=3,mtime=0)
        self.key = hashlib.sha256(self.blob).hexdigest()
        return dict(key=self.key, bytes=len(self.blob))

    def piece(self, *, key, offset, size):
        need(self.key and key == self.key and type(offset) == type(size) == int and
             0 <= offset < len(self.blob) and 1 <= size <= 512*1024, "请重新读取本轮三维数据。")
        return dict(offset=offset,base64=base64.b64encode(self.blob[offset:offset+size]).decode("ascii"))

    def request(self, task, args):
        need(type(task) == str and type(args) == dict, "请提供报告操作及参数。")
        if task == "recent" and not args:
            return dict(**recent(self.work), current=self.poll() or None)
        if task == "poll":
            return self.poll(**args)
        if task == "review":
            return report(self.work, **args)
        if task == "scene":
            return self.open_scene(**args)
        if task == "piece":
            return self.piece(**args)
        if task == "example" and not args:
            return desk_linxi.create(self.work)
        if task == "choose" and self.desktop:
            return choose(self.work,**args)
        if task == "reveal" and self.desktop:
            return show_folder(self.work,**args)
        if task in ("sections","save_sections"):
            import section_inputs
            result=section_inputs.process(self.work,args,save=task=="save_sections",illustrations=True)
            if result.get("teaching") and "routes" in result:
                sample=L.data(desk_linxi.SAMPLE,256*1024)
                if L.sha(desk_linxi.SAMPLE)==desk_linxi.SOURCE and result["design_sha256"]==sample["drifts"]["design_sha256"]:
                    result["linxi_ready"]=True
            return result
        if task == "preview":
            return chain.preview(self.work, **args)
        if task == "start":
            return self.launch(args)
        raise L.LinkError("此窗口不支持该报告操作。")
