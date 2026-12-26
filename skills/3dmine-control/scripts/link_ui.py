"""Local, non-destructive joint modeling window for a verified report project."""
from __future__ import annotations

from datetime import datetime
import gc
import math
import os
from pathlib import Path
import queue
import re
import sys
import tkinter as tk
from tkinter import filedialog, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from project_ui import BG, CARD, FONT, INK, Workbench
from report_source import _local


TARGETS = {
    "cad": "AutoCAD 2026 · DXF",
    "gis": "GIS · QGIS / CloudCompare",
    "ventsim": "Ventsim DESIGN 6 · 井巷风路",
    "solidcraft": "SolidCraft · 井巷实体",
    "hintcad": "纬地 · CAD 2014 交换",
}
STAGES = {"native_ready": "已核对原生文件", "native_pending": "待补原生工程", "needs_inputs": "待补设计资料"}
SCENES = {"overview": "联合概览", "design": "设计全图", "model": "原块模型", "drifts": "井巷实体",
          "drilling": "钻孔与块心", "blocks": "原块外形", "cut": "境界裁切块", "road": "道路与境界",
          "block_surface": "原块外表面"}
STATES = {"dwg_verified": "DWG 重开核对通过", "dxf_verified": "DXF 读回通过",
          "dwg_unverified": "DWG 未核实，保留 DXF", "file_verified": "交换文件已核对",
          "verified": "实体读回通过", "unverified": "实体未验证", "needs_review": "需要复核",
          "needs_conditions": "待补条件", "initial_ready": "初始模型", "template_missing": "缺少原厂模板",
          "independent_verified": "独立试算已回读", "independent_only": "仅独立试算"}
INTRO = """选择「我的地质报告」生成的项目文件夹。窗口会核对工程基线，列出能生成的成果。

灰色选项暂不可用。补齐资料、完成方案或补建原生工程后，重新读取项目。

联用井巷时勾选 Ventsim 并选参数，再点「三软件全段联用」。可不选参数先看分段与缺项。独立风网先凭摘要选旧批复核，再点「风网转总装」选定位文件。\n\n每次生成新批次，保留原件。旧批次先填外部留存的 SHA-256 再选旧批复核，才能继续准备纬地或 F5 副本。已有复测任务可直接填任务摘要并选任务核对。"""
LIMIT = "交换文件仍需在目标软件中导入并复核。生成文件不表示已完成原厂解算或工程审查。"


def _require(ok, note):
    if not ok:
        raise ValueError(note)


def _call(method, *args, **kwargs):
    # Imported only on the worker, so the controls also work in a partial installation.
    import mine_link
    return getattr(mine_link, method)(*args, **kwargs)


def _folder(path):
    path = Path(path)
    _require(path.is_absolute() and path.name, "请选择本机项目或批次文件夹的完整路径。")
    path = _local(path)
    _require(path.is_dir(), "未找到所选文件夹，请核对位置。")
    return path


def _scene_title(key):
    period = re.fullmatch(r"(base|cap)_([0-9]{3,5})", key)
    if period:
        label = "基准" if period[1] == "base" else "能力约束"
        return f"{label} · 第 {int(period[2])} 期"
    return SCENES.get(key, key)


def _batch_name(name):
    _require(len(name) <= 80, "请使用不超过 80 个字符的批次名。")
    _require(name and name == name.strip() and name not in (".", "..")
             and not re.search(r'[/\\:<>|?*"\x00-\x1f]', name), "批次名只填单个目录名，不能含路径或首尾空格。")
    return name


def _fresh():
    return datetime.now().strftime("建模-%Y%m%d-%H%M%S-%f")[:-3]


def _settings(work, text):
    if not text.strip():
        return None
    path = Path(text.strip())
    _require(not path.drive or path.is_absolute(), "请选择参数文件的完整路径。")
    path = _local(path if path.is_absolute() else work / path)
    _require(path.is_relative_to(work), "风路参数文件需放在项目上级工作目录内。")
    _require(path.suffix.lower() == ".json" and path.is_file(), "请选择现有的风路参数 JSON 文件。")
    return path.relative_to(work).as_posix()


def _station(text):
    text = text.strip()
    _require(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", text),
             "起始桩号按米填写，例如 K1+250 填 1250。")
    value = float(text)
    _require(math.isfinite(value) and 0 <= value <= 1e9 and abs(value-round(value, 3)) < 1e-10,
             "起始桩号范围为 0 至 10 亿米，最多三位小数。")
    return value


def _digest(text):
    value = (text or "").strip().lower()
    _require(not value or re.fullmatch("[0-9a-f]{64}", value), "SHA-256 应为 64 位十六进制字符。")
    return value or None


def _receipt(info, work, batch, pin=None):
    _require(info.get("ok"), info.get("note") or "批次核对未通过，请查看错误提示。")
    _require(info.get("batch") == batch, "返回的批次名发生变化，请重新核对。")
    folder = _folder(work / "联合建模" / _batch_name(batch))
    index = _local(folder / "index.html")
    _require(Path(info["folder"]) == folder and Path(info["index"]) == index and index.is_file(),
             "批次输出位置异常，不能打开，请复核目录。")
    digest = _digest(info.get("sha256"))
    _require(digest and (not pin or digest == pin), "批次摘要缺失或与留存值不符。")
    return folder, digest


def _summary(info):
    lines = [f"批次　{info['batch']}" + ("　·　教学数据" if info.get("teaching") else "")]
    if info.get("status") == "review":
        lines.append("有待复核项，请先查看下方提示。")
    for key, result in info.get("results", {}).items():
        label = "三软件联用" if key=="shared" else TARGETS.get(key, key)
        detail = STATES.get(result.get("status")) or result.get("note") or "详见批次首页"
        lines.append(label + "　" + str(detail))
        values = result.get("summary") or result.get("metrics") or result
        if isinstance(values, dict):
            fields = (("layers", "图层"), ("cloud_points", "点云数"), ("stations", "桩号数"),
                      ("nodes", "节点"), ("airways", "风路"), ("verified_count", "已核验段数"),
                      ("requested", "请求段数"), ("volume_m3", "棱柱量 m³"))
            stats = [f"{title} {values[k]:.9g}" for k, title in fields if type(values.get(k)) in (int, float)]
            if stats:
                lines.append("　" + "　".join(stats))
    if info.get("warnings"):
        lines += ["", "需复核", *["• " + str(w) for w in info["warnings"]]]
    lines += ["", info.get("note") or LIMIT, "", str(info["folder"]), "批次 SHA-256（请另存）", info["sha256"]]
    return "\n".join(lines)


def _native_summary(data):
    if data["status"] == "prepared":
        rows = [data["batch"]+"　·　准备完成，尚未启动软件", "打开输入文件", data["entry"],
                "另存到指定位置", data["save_as"], "", "复测任务 SHA-256（请在目录外留存）",
                data["task_sha256"], "任务号  "+data["run_id"]]
        rows.extend("注意　"+s for s in data["summary"].get("warnings", []))
        rows.extend(f"{n}. {s}" for n,s in enumerate(data["steps"],1))
        return "\n".join(rows)
    rows = [data["batch"]+"　·　"+("文件核对通过" if data["file_checks_passed"] else "待复查"),
            data["note"], data["return_path"]]
    details = data.get("details", {})
    if data["kind"] == "ventsim":
        rows.extend(f"风路 {r['id']}　{r['saved_m3s']:.5g} m³/s" for r in details.get("flows", []))
        if details.get("surface_changed") or details.get("surface_needs_review"):
            rows.append(f"地表标高需复核　初值 {details.get('before_surface_m')} m，回件 {details.get('after_surface_m')} m")
        if details.get("proof"):
            p = details["proof"]
            rows.append(f"节点最大流量差 {p['max_node_residual_m3s']:.4g} m³/s　回路最大压力差 {p['max_loop_residual_pa']:.4g} Pa")
    elif details:
        rows.append(f"交点 {details['total']} 个　顺序与坐标{'一致' if details['control_match'] else '需复核'}　曲线参数{'一致' if details['curve_fields_match'] else '需复核'}")
    if data.get("return_sha256"):
        rows += ["回件 SHA-256", data["return_sha256"]]
    return "\n".join(rows)


def _exchange(work, kind, **args):
    import native_exchange as nx
    if "batch" in args:
        return nx.prepare(work,kind,**args)
    return nx.check(work,kind,**args)


def _resume_exchange(folder, digest):
    import native_exchange as nx
    _require(folder.parent.name == nx.EXCHANGE_RUNS and re.fullmatch(nx.RUN,folder.name),
             "请选择「原生联动」里的单轮任务文件夹。")
    work=folder.parent.parent
    seal=nx.link.api().regular(folder/nx.EXCHANGE_SEAL,16*1024)
    _require(digest and nx.link.sha(seal)==digest, "请核对独立留存的任务摘要，所选任务不匹配。")
    kind=nx.link.data(seal,16*1024).get("kind")
    _require(kind in nx.ENTRY, "任务类型不受支持。")
    return _exchange(work,kind,run_id=folder.name,task_sha256=digest)


class LinkWindow(Workbench):
    """Use the report workbench's scrolling, controls and Tk-safe worker queue."""

    def __init__(self, root, project=None, *, suite=False):
        self.suite = suite
        self.suite_plan = {}
        self.root = root
        self.pending = None
        self.messages = queue.Queue()
        self.buttons, self.controls = [], []
        self.current = self.receipt = None
        self.info = {}
        self.scene_keys, self.routes = [], {}
        self.status = tk.StringVar(root, "请选择报告项目，或复核已有批次")
        self.path = tk.StringVar(root, "尚未选取报告项目")
        self.stage = tk.StringVar(root, "等待选取")
        self.batch = tk.StringVar(root, _fresh())
        self.checked = {key: tk.BooleanVar(root) for key in TARGETS}
        self.dwg = tk.BooleanVar(root)
        self.all_segments = tk.BooleanVar(root)
        self.vent_settings = tk.StringVar(root)
        self.start_station = tk.StringVar(root, "0")
        self.old_digest = tk.StringVar(root)
        self.task_digest = tk.StringVar(root)
        self.task_dir = None
        self.native_targets = set()
        self.sc_receipt = None
        self.trusted_receipt = False
        root.title("矿山设计 · Mining CAD MCP" if suite else "3DMine　/　联合建模")
        root.configure(bg=BG)
        width = min(1120, max(480, root.winfo_screenwidth()-50))
        height = min(760, max(360, root.winfo_screenheight()-105))
        root.geometry(f"{width}x{height}")
        root.minsize(min(width, 600), min(height, 400))
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        self.style()

        head = tk.Frame(root, bg=INK, padx=14, pady=9)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(head, text="矿山设计" if suite else "3DMine   /   联合建模", bg=INK, fg=CARD,
                 font=(FONT, 14, "bold")).pack(side="left")
        tk.Label(head, textvariable=self.stage, bg=INK, fg="#bce8df",
                 font=(FONT, 10)).pack(side="right")
        if suite:
            self.report_btn=self.btn(head,"报告建模",self._suite_report)
            self.practice_btn=self.btn(head,"练习题库",self._suite_practice)
            self.guide_btn=self.btn(head,"联用指南",self._suite_help)
            self.suite_btn=self.btn(head,"按方案生成全套",self._suite_build,True)
            for widget in (self.report_btn,self.practice_btn,self.guide_btn,self.suite_btn):
                widget.pack(side="left",padx=(8,0))
        body = self.scrollable_body()
        body.columnconfigure(0, weight=11, uniform="columns")
        body.columnconfigure(1, weight=10, uniform="columns")
        body.rowconfigure(1, weight=1)
        top = tk.Frame(body, bg=CARD, padx=12, pady=10)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.choose = self.btn(top, "选择报告项目", self.pick_project, True)
        self.choose.pack(side="left")
        self.demo_btn=self.btn(top,"联用练习",self.demo)
        self.demo_btn.pack(side="left",padx=(6,0))
        self.refresh = self.btn(top, "重新读取", lambda: self.load(self.current))
        self.refresh.pack(side="right")
        ttk.Entry(top, textvariable=self.path, font=(FONT, 10), state="readonly", width=15).pack(
            side="left", fill="x", expand=True, padx=10)

        left = tk.Frame(body, bg=CARD, padx=14, pady=10)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 4))
        left.columnconfigure(0, weight=1)
        self._targets(left)
        right = tk.Frame(body, bg=CARD, padx=14, pady=10)
        right.grid(row=1, column=1, sticky="nsew", padx=(4, 0))
        right.columnconfigure(0, weight=1)
        self._results(right)

        foot = tk.Frame(root, bg=INK, padx=13, pady=7)
        foot.grid(row=2, column=0, sticky="ew")
        self.progress = ttk.Progressbar(foot, mode="indeterminate", length=108)
        self.progress.pack(side="right")
        tk.Label(foot, textvariable=self.status, bg=INK, fg="#d3eeea",
                 font=(FONT, 9), width=2, anchor="w").pack(side="left", fill="x", expand=True)
        self.write(("从「报告建模」开始，或选择已有报告项目。点「按方案生成全套」将读取全部适用专题，并按本轮基线核对。若只需要选中的几个目标，请点「生成所选成果」。\n\n" if suite else "")+INTRO)
        self.set_busy(False)
        if project:
            self.guard(lambda: self.load(project))

    def _targets(self, parent):
        self.title(parent, "01   选择成果", 0)
        self.toggles = {}

        def check(key, row):
            strip = self.strip(parent, row, pady=(5, 1))
            toggle = self.checkbox(strip, TARGETS[key], self.checked[key])
            toggle.configure(command=self.sync, font=(FONT, 10, "bold"))
            strip.columnconfigure(0, weight=1)
            toggle.grid(row=0, column=0, sticky="w")
            self.toggles[key] = toggle
            return strip

        def line(row):
            ttk.Separator(parent).grid(row=row, sticky="ew", pady=(10, 4))

        self.dwg_box = self.checkbox(check("cad", 1), "调用 2026 另转 DWG", self.dwg)
        self.dwg_box.grid(row=0, column=1, sticky="e")
        check("gis", 2)
        row = self.strip(parent, 3)
        self.plain(row, "CAD / GIS 场景").pack(side="left")
        self.scene = self._combo(row, 16)
        line(4)

        check("ventsim", 5)
        row = self.strip(parent, 6)
        self.vent_input = self.entry(row, self.vent_settings)
        self.vent_input.pack(side="left", fill="x", expand=True)
        self.pick_vent = self.btn(row, "选参数", self.select_settings)
        self.pick_vent.pack(side="left", padx=5)
        self.clear_vent = self.btn(row, "清空", lambda: self.vent_settings.set(""))
        self.clear_vent.pack(side="left")
        self.label(parent, "留空只出几何和缺项。参数需有来源、摩擦系数和断面策略。", 7)
        line(8)

        self.all_box = self.checkbox(check("solidcraft", 9), "逐段生成全部", self.all_segments)
        self.all_box.configure(command=self.sync)
        self.all_box.grid(row=0, column=1, sticky="e")
        row = self.strip(parent, 10)
        self.plain(row, "路线").pack(side="left")
        self.route = self._combo(row, 12)
        self.route.bind("<<ComboboxSelected>>", self.route_changed)
        self.plain(row, "段号").pack(side="left")
        self.segment = self._combo(row, 5)
        self.label(parent, "每段单独建模，局部毫米坐标。斜接头和交汇扣重另核。", 11)
        line(12)

        row = check("hintcad", 13)
        self.station_input = self.entry(row, self.start_station, width=9)
        self.station_input.grid(row=0, column=2, sticky="e")
        self.plain(row, "起始桩号（m）").grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.label(parent, "纬地使用 2014 交换资料。上方 DWG 转换只调用 2026。", 14)

    @staticmethod
    def _combo(parent, width):
        box = ttk.Combobox(parent, width=width, state="readonly", font=(FONT, 10))
        box.pack(side="left", fill="x", expand=True, padx=(7, 9))
        return box

    def _results(self, parent):
        self.title(parent, "02   新建批次", 0)
        row = self.strip(parent, 1)
        self.plain(row, "批次名").pack(side="left")
        self.entry(row, self.batch).pack(side="left", fill="x", expand=True, padx=7)
        self.btn(row, "换新名称", lambda: self.batch.set(_fresh())).pack(side="right")
        self.label(parent, "写入项目上级目录下的「联合建模」，已有批次不覆盖。", 2)
        row = self.strip(parent,3)
        self.generate = self.btn(row, "生成所选成果", self.build, True)
        self.shared_build = self.btn(row, "三软件全段联用", lambda: self.build(True), True)
        self.reverse_build = self.btn(row, "风网转总装", self.from_vent)
        for widget in (self.generate,self.shared_build,self.reverse_build):
            widget.pack(side="left",expand=True,fill="x",padx=2,pady=(6,7))
        self.title(parent, "03   结果与复核", 4)
        parent.rowconfigure(5, weight=1)
        self.output = ScrolledText(parent, width=24, height=7, wrap="char", bg="#f3f7f6", fg=INK,
                                   font=(FONT, 10), relief="flat", padx=10, pady=9, spacing3=4)
        self.output.grid(row=5, sticky="nsew", pady=(4, 6))
        row = self.strip(parent, 6)
        self.page = self.btn(row, "打开首页", lambda: self.open_result(True))
        self.folder = self.btn(row, "批次目录", self.open_result)
        self.recheck = self.btn(row, "复核本批", self.verify_current)
        self.sc_check = self.btn(row,"核对 SC",self.solid_return)
        for widget in (self.page, self.folder, self.recheck, self.sc_check):
            widget.pack(side="left", expand=True, fill="x", padx=2)
        row = self.strip(parent, 7)
        self.plain(row, "旧批次 SHA-256（选填）").pack(side="left")
        self.entry(row, self.old_digest).pack(side="left", expand=True, fill="x", padx=5)
        self.old = self.btn(row, "选旧批复核", self.pick_existing)
        self.old.pack(side="right")
        self.title(parent, "04   软件内复测", 8)
        row = self.strip(parent,9)
        self.prep = {}
        for kind,text in (("hintcad","纬地副本"),("ventsim","F5 副本")):
            self.prep[kind] = self.btn(row,text,lambda k=kind:self.prepare_native(k))
            self.prep[kind].pack(side="left",expand=True,fill="x",padx=2)
        self.task_folder = self.btn(row,"任务目录", self.open_task)
        self.task_check = self.btn(row,"核对回件", lambda:self.check_task(False))
        for b in self.task_folder,self.task_check:
            b.pack(side="left",expand=True,fill="x",padx=2)
        row = self.strip(parent,10)
        self.plain(row,"任务 SHA-256").pack(side="left")
        self.entry(row,self.task_digest).pack(side="left",expand=True,fill="x",padx=5)
        self.resume_task = self.btn(row,"选任务核对",lambda:self.check_task(True))
        self.resume_task.pack(side="right")

    def set_busy(self, busy):
        for widget in self.buttons + self.controls:
            widget.configure(state="disabled" if busy else "normal")
        if busy:
            self.progress.start(25)
            for widget in self.scene, self.route, self.segment:
                widget.configure(state="disabled")
        else:
            self.progress.stop()
            self.sync()

    def run(self, label, fn, done):
        # Finalize cycles from previously destroyed windows on Tk's thread.
        # A large worker import or geometry run can otherwise collect their
        # Tcl variables on that worker, where Tcl calls are not safe.
        gc.collect()
        super().run(label, fn, done)

    def sync(self):
        if self.pending is not None:
            return
        available = set(self.info.get("targets", ())) if self.info.get("ok") else set()
        if not self.routes:
            available.discard("solidcraft")
        active = set()

        def enable(widget, condition, kind="normal"):
            widget.configure(state=kind if condition else "disabled")

        for key, widget in self.toggles.items():
            enable(widget, key in available)
            # Keep the full project label visible beside its optional controls when
            # the theme recomputes the width of disabled buttons at a new DPI.
            widget.master.columnconfigure(0, minsize=widget.winfo_reqwidth())
            if key not in available:
                self.checked[key].set(False)
            if self.checked[key].get():
                active.add(key)
        if "cad" not in active:
            self.dwg.set(False)
        if "solidcraft" not in active:
            self.all_segments.set(False)
        enable(self.dwg_box, "cad" in active)
        enable(self.scene, active & {"cad", "gis"} and self.scene_keys, "readonly")
        for widget in self.vent_input, self.pick_vent, self.clear_vent:
            enable(widget, "ventsim" in active)
        enable(self.all_box, "solidcraft" in active and len(self.info.get("segments", [])) <= 250)
        for widget in self.route, self.segment:
            enable(widget, "solidcraft" in active and not self.all_segments.get(), "readonly")
        enable(self.station_input, "hintcad" in active)
        enable(self.refresh, self.current is not None)
        enable(self.generate, self.current and active)
        if self.suite:enable(self.suite_btn,self.current and self.info.get("ok") and self.suite_plan.get("ready"))
        enable(self.shared_build, self.current and {"ventsim","solidcraft"}<=available
               and "drifts" in self.scene_keys and len(self.info.get("segments",[]))<=250)
        enable(self.reverse_build,self.receipt and self.trusted_receipt and self.native_targets=={"ventsim"})
        for widget in self.page, self.folder, self.recheck:
            enable(widget, self.receipt is not None)
        if self.sc_receipt and self.sc_receipt[0]!=self.receipt:self.sc_receipt=None
        enable(self.sc_check,self.receipt and self.trusted_receipt and "shared" in self.native_targets)
        self.sc_check.configure(text="另建复核稿" if self.sc_receipt else "核对 SC")
        for kind,b in self.prep.items():
            enable(b, self.receipt and kind in self.native_targets)
        for b in self.task_folder,self.task_check:
            enable(b,self.task_dir is not None)

    def error(self, exc):
        if self.stage.get() == "读取项目中":
            self.stage.set("项目读取未通过")
        self.status.set("请核对提示后重试")
        self.write("操作未完成\n\n" + (str(exc) or type(exc).__name__) +
                   "\n\n如有部分输出，请保留该目录并换新批次名。项目有变动时请重新读取。")

    def pick_project(self):
        path = filedialog.askdirectory(parent=self.root, mustexist=True, title="选择已生成的报告项目",
                                       initialdir=str(self.current.parent) if self.current else None)
        if path:
            self.load(path)

    def load(self, path):
        folder = _folder(path)
        self.current = folder
        self.info, self.receipt, self.routes, self.scene_keys = {}, None, {}, []
        self.reset_task()
        self.trusted_receipt = False
        self.path.set(str(folder))
        self.stage.set("读取项目中")
        self.batch.set(_fresh())
        self.start_station.set("0")
        self.vent_settings.set("")
        self.old_digest.set("")
        self.dwg.set(False)
        self.all_segments.set(False)
        for var in self.checked.values():
            var.set(False)
        for box in self.scene, self.route, self.segment:
            box.configure(values=())
            box.set("")
        self.run("正在核对项目和可用成果", lambda: _call("status", folder.parent, folder.name), self.loaded)

    def loaded(self, data):
        _require(data.get("project") == self.current.name, "项目与当前目录不符，请重新读取。")
        label = STAGES.get(data.get("stage"), "状态待核")
        self.stage.set(label)
        routes = {}
        for record in data.get("segments", []):
            key, number = record["route"], record["segment"]
            _require(isinstance(key, str) and key and type(number) is int and number > 0, "井巷段记录无效。")
            routes.setdefault(key, []).append(number)
        self.routes = routes
        self.route.configure(values=list(routes))
        if routes:
            self.route.current(0)
            self.route_changed()
        self.scene_keys = list(data.get("scenes", []))
        self.scene.configure(values=[_scene_title(k) for k in self.scene_keys])
        if self.scene_keys:
            self.scene.current(self.scene_keys.index("overview") if "overview" in self.scene_keys else 0)
        self.info = data
        targets = [key for key in TARGETS if key in data.get("targets", ()) and data.get("ok")]
        if not self.routes and "solidcraft" in targets:
            targets.remove("solidcraft")
        for key in ("cad", "gis"):
            self.checked[key].set(key in targets)
        self.status.set(f"{self.current.name}　·　{label}　·　{len(targets)} 项可用")
        lines = [label + ("　·　教学数据" if data.get("teaching") else "")]
        if data.get("crs") and data.get("z_datum"):
            lines.append(data["crs"] + "　·　" + data["z_datum"])
        lines.append(str(data.get("note") or "").replace("native_prepare", "报告工作台的「补建原生」"))
        if self.suite:
            import mine_link
            self.suite_plan=mine_link.mod("mining_suite").route(data)
            plan=self.suite_plan
            if plan["ready"]:
                lines+=["","全套　"+"、".join(plan["applications"]),
                        "场景　"+_scene_title(plan["scene"])+"。全套按专题自动选取，不限左侧勾选范围。"]
            lines+=plan["missing"]+plan["options"]
        if self.routes:
            lines.append(f"井巷　{len(self.routes)} 条路线，{sum(map(len, self.routes.values()))} 段")
            if len(data["segments"]) > 250:
                lines.append("联合批次逐段生成最多 250 段，本轮请单选具体段号。")
        if not targets:
            lines.append("暂无可输出的成果。请核对本轮资料和原生工程状态。")
        for key, title in (("baseline_sha256", "项目基线"), ("native_sha256", "原生工程")):
            if data.get(key):
                lines += ["", title + " SHA-256", data[key]]
        self.write("\n".join(lines))

    def route_changed(self, event=None):
        numbers = self.routes.get(self.route.get(), [])
        self.segment.configure(values=[str(n) for n in numbers])
        if numbers:
            self.segment.current(0)
        else:
            self.segment.set("")

    def select_settings(self):
        work = self.current.parent
        path = filedialog.askopenfilename(parent=self.root, title="选择有依据的风路参数 settings.json",
                                          initialdir=str(work), filetypes=[("风路参数", "*.json")])
        if path:
            self.vent_settings.set(_settings(work, path))

    def _suite_report(self):
        import project_ui
        return project_ui.main(parent=self.root)

    def _suite_practice(self):
        import practice,practice_ui
        child=tk.Toplevel(self.root)
        return practice_ui.Desk(child,practice.DEF_HOME,"P12",practice.LOCAL)

    def _suite_help(self):
        path=Path(__file__).resolve().parents[3]/"三软件联用.html"
        if not path.is_file():path=Path(__file__).resolve().parents[1]/"references/shared-model.md"
        _require(path.is_file(),"请完整安装统一入口与联用说明。")
        os.startfile(str(_local(path)))

    def _suite_build(self):
        _require(self.current and self.suite_plan.get("ready"),"请先选择具有原生场景的报告项目。")
        work=self.current.parent
        plan=self.suite_plan
        batch=_batch_name(self.batch.get())
        opts=dict(project=self.current.name,batch=batch,expected_sha256=plan["baseline_sha256"],
                  native_sha256=plan["native_sha256"],dwg=self.checked["cad"].get() and self.dwg.get())
        if "ventsim" in plan["targets"] and self.checked["ventsim"].get():
            opts["vent_settings"]=_settings(work,self.vent_settings.get())
        if "hintcad" in plan["targets"] and self.checked["hintcad"].get():
            opts["start_station_m"]=_station(self.start_station.get())
        self.receipt=None
        self.reset_task()
        self.dwg.set(False)
        def launch():
            import mine_link
            return mine_link.mod("mining_suite").build(work,**opts)
        def done(data):
            self.receipt=_receipt(data,work,batch)
            self.reset_task(data["results"])
            self.trusted_receipt=True
            self.status.set(batch+"　·　已复核批次文件，专业结论另查")
            self.write(_summary(data))
            self.batch.set(_fresh())
        self.run("按本轮专题生成并复核整套文件",launch,done)

    def demo(self):
        selected=filedialog.askdirectory(parent=self.root,mustexist=True,title="选择练习的本机工作区，示例将按新名称单独保存")
        if not selected:return
        work=_folder(selected)
        batch="联用练习-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        def create():
            import shared_model
            return shared_model.practice(work,batch)
        def done(data):
            self.receipt=_receipt(data,work,batch)
            self.reset_task(data["results"])
            self.trusted_receipt=True
            self.write("练习　找到 4 号风路，核对起终点、实体编号和独立试算风量。"
                       "再比较 2 号风路，留意两支风阻与分流差异。\n\n"+_summary(data))
            self.status.set("教学练习已生成，点「打开首页」查看")
            self.batch.set(_fresh())
        self.run("生成七条风路的联用练习",create,done)

    def solid_return(self):
        _require(self.receipt and self.trusted_receipt and "shared" in self.native_targets,
                 "请先用清单摘要核对报告联用批次。")
        folder,pin=self.receipt
        work=folder.parent.parent
        if not self.sc_receipt:
            name=filedialog.askopenfilename(parent=self.root,title="选工作区内的 SolidCraft 总装另存副本",
                   initialdir=str(work),filetypes=[("SolidCraft 总装","*.sc")])
            if not name:return
            path=_local(Path(name))
            _require(path.is_relative_to(work) and not path.is_relative_to(folder),"请选择工作区内、原批次外的 SC 副本。")
            rel=path.relative_to(work).as_posix()
            def inspect_sc():
                import solid_return
                return solid_return.check(work,folder.name,pin,rel)
            def show(report):
                if report["can_rebuild"]:self.sc_receipt=(self.receipt,rel,report["model_sha256"])
                self.status.set("已核对长度，请查看变更明细")
                lines=[f"变更 {report['changed_count']} 段　·　原件未修改"]
                for s in report["changes"]:
                    lines.append(f"{s['body']} / {s['route']} 第 {s['segment']} 段 / 风路 {s['airway_id']}　"
                                 f"{s['before_m']:.6g} → {s['after_m']:.6g} m")
                    old=" / ".join(f"{v:.10f}".rstrip("0").rstrip(".") for v in s["before_end_m"])
                    new=" / ".join(f"{v:.10f}".rstrip("0").rstrip(".") for v in s["after_end_m"])
                    lines.append("终点（东 / 北 / 高，m）　"+old+" → "+new)
                lines+=report["blockers"]+[report["note"]]
                if self.sc_receipt:lines.append("确认明细后，点「另建复核稿」并填写调整依据。复核本批可重新选件。")
                self.write("\n".join(lines))
            self.run("只读核对 SC 长度参数",inspect_sc,show)
            return
        original,rel,model_hash=self.sc_receipt
        _require(original==self.receipt,"联用批次已更换，请重选回件。")
        batch=_batch_name(self.batch.get())
        basis=simpledialog.askstring("长度复核稿","请填写本次调整的依据和用途。只生成新批次，原设计不变。",parent=self.root)
        if not basis:return
        def create():
            import solid_return
            return solid_return.build(work,batch,folder.name,pin,rel,model_hash,basis)
        def done(data):
            self.receipt=_receipt(data,work,batch)
            self.reset_task(data["results"])
            self.trusted_receipt=True
            self.write(_summary(data))
            self.status.set(batch+"　·　已另建长度复核稿")
            self.batch.set(_fresh())
        self.run("重建三软件几何复核稿",create,done)

    def from_vent(self):
        _require(self.receipt and self.trusted_receipt and self.native_targets=={"ventsim"},
                 "请先用原批次摘要复核独立矩形风网。")
        folder,pin=self.receipt
        work=folder.parent.parent
        path=filedialog.askopenfilename(parent=self.root,title="选择风网定位依据，明确坐标系、高程与轴线位置",
                                       initialdir=str(work),filetypes=[("米制定位","*.json")])
        if not path:return
        batch=_batch_name(self.batch.get())
        opts=dict(batch=batch,expected_sha256=pin,source_batch=folder.name,placement=_settings(work,path))
        if self.task_dir and (self.task_dir/"F5.vsm").is_file():
            _require(self.task_dir.parent.parent==work,"回件与原风网应在同一工作区。")
            opts.update(run_id=self.task_dir.name,task_sha256=_digest(self.task_digest.get()))
        def create():
            import shared_model
            return shared_model.build(work,**opts)
        def done(data):
            self.receipt=_receipt(data,work,batch)
            self.reset_task(data["results"])
            self.trusted_receipt=True
            self.write(_summary(data))
            self.status.set(batch+"　·　请打开首页查看三软件对照")
            self.batch.set(_fresh())
        self.run("按风路恢复矩形实体并核对定位",create,done)

    def build(self, shared=False):
        _require(self.current and self.info.get("ok"), "请先读取可用的项目。")
        project = self.current
        work = project.parent
        batch = _batch_name(self.batch.get())
        destination = _local(work / "联合建模" / batch)
        _require(project != destination.parent and not destination.exists(), "输出目录已存在，请更换批次名或项目。")
        targets = ["ventsim","solidcraft"] if shared else [k for k, var in self.checked.items() if var.get()]
        _require(targets and set(targets) <= set(self.info.get("targets", [])), "请选择当前项目可生成的成果。")
        scene = "overview"
        if "cad" in targets or "gis" in targets:
            i = self.scene.current()
            _require(0 <= i < len(self.scene_keys), "请选择 CAD / GIS 场景。")
            scene = self.scene_keys[i]
        route, segment, all_segments = None, 1, False
        if "solidcraft" in targets:
            all_segments = shared or self.all_segments.get()
            _require(self.routes, "当前项目没有可供建模的井巷段。")
            if not all_segments:
                route = self.route.get()
                _require(route in self.routes and self.segment.get() in {str(n) for n in self.routes[route]},
                         "请重新选择已核对的井巷路线和段号。")
                segment = int(self.segment.get())
        # Resolve every widget before starting the worker. Never pass a Tcl object to a thread.
        opts = dict(
            scene=scene, route=route, segment=segment, all_segments=all_segments,
            dwg="cad" in targets and self.dwg.get(),
            start_station_m=_station(self.start_station.get()) if "hintcad" in targets else 0.0,
            vent_settings=_settings(work, self.vent_settings.get()) if "ventsim" in targets else None,
            expected_sha256=_digest(self.info.get("baseline_sha256")),
            native_sha256=_digest(self.info.get("native_sha256")),
        )
        if shared:opts["shared"]=True
        self.receipt = None
        self.dwg.set(False)
        self.all_segments.set(False)

        def done(data):
            self.receipt = _receipt(data, work, batch)
            self.reset_task(data.get("results", {}))
            self.trusted_receipt = True
            label = "含待复核项" if data.get("status") == "review" else "已生成"
            self.status.set(f"{batch}　·　{label}")
            self.write(_summary(data))
            self.batch.set(_fresh())

        self.run(f"生成 {batch}，共 {len(targets)} 项",
                 lambda: _call("build", work, project.name, batch, targets, **opts), done)

    def reset_task(self, targets=()):
        self.sc_receipt = None
        self.task_dir = None
        self.task_digest.set("")
        self.native_targets = set(targets)

    def prepare_native(self,kind):
        _require(self.receipt and kind in self.native_targets, "请先生成本批，或用留存摘要复核已有批次。")
        folder,pin=self.receipt
        self.task_dir=None
        self.task_digest.set("")
        def done(data):
            self.task_dir=_folder(data["folder"])
            self.task_digest.set(data["task_sha256"])
            self.status.set("副本已就绪，请在目标软件内操作后另存")
            self.write(_native_summary(data))
        self.run("核对原件并准备复测副本",
                 lambda:_exchange(folder.parent.parent,kind,batch=folder.name,expected_sha256=pin),done)

    def open_task(self):
        _require(self.task_dir is not None,"请先准备或选取任务。")
        os.startfile(str(_folder(self.task_dir)))

    def check_task(self,pick):
        pin=_digest(self.task_digest.get())
        _require(pin,"请先填入独立留存的复测任务 SHA-256。")
        directory=self.task_dir
        if pick:
            name=filedialog.askdirectory(parent=self.root,title="选择「原生联动」内的任务目录",mustexist=True)
            if not name:return
            directory=_folder(name)
        _require(directory is not None,"请先选取任务目录。")
        def done(data):
            self.task_dir=directory
            self.status.set("回件字段已核对，原厂操作另查" if data["file_checks_passed"] else "查看下方回件提示")
            self.write(_native_summary(data))
        self.run("核对任务、原件与另存值",lambda:_resume_exchange(directory,pin),done)

    def verify_current(self):
        _require(self.receipt, "请先生成或选取批次。")
        folder,pin=self.receipt
        self._verify(folder,pin,same=True)

    def pick_existing(self):
        pin = _digest(self.old_digest.get())
        initial = self.current.parent / "联合建模" if self.current else None
        if initial and not initial.is_dir():
            initial = self.current.parent
        name = filedialog.askdirectory(parent=self.root, title="选择「联合建模」下的批次文件夹",
                                       initialdir=str(initial) if initial else None, mustexist=True)
        if name:
            self._verify(_folder(name), pin)

    def _verify(self, folder, pin,same=False):
        _require(folder.parent.name == "联合建模", "请选择「联合建模」下的单个批次目录。")
        work, batch = folder.parent.parent, _batch_name(folder.name)
        self.sc_receipt=None
        trusted=bool(pin and (not same or self.trusted_receipt))
        if not same:self.reset_task()
        self.receipt = None

        def done(data):
            self.receipt = _receipt(data, work, batch, pin)
            self.trusted_receipt=trusted
            self.native_targets=set(data.get("targets",())) if trusted else set()
            self.old_digest.set("")
            self.status.set(f"{batch}　·　已复核批次文件")
            evidence = "已核对留存摘要。" if trusted else "未提供外部摘要，仅核对批次内部记录。使用软件内复测前请凭留存摘要选旧批复核。"
            self.write(evidence + "\n\n" + _summary(data))

        self.run(f"复核批次 {batch}", lambda: _call("verify", work, batch, expected_sha256=pin), done)

    def open_result(self, page=False):
        _require(self.receipt, "请先生成或复核批次。")
        folder, _ = self.receipt
        page_path="shared/index.html" if "shared" in self.native_targets else "index.html"
        target = _local(folder / page_path if page else folder)
        _require(target.is_file() if page else target.is_dir(), "文件位置已变动，请重新复核。")
        os.startfile(str(target))


def main(project=None, *, parent=None, suite=False):
    root = tk.Toplevel(parent) if parent is not None else tk.Tk()
    app = LinkWindow(root, project, suite=suite)
    if parent is None:
        root.mainloop()
    return app


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="打开 3DMine 联合建模窗口")
    parser.add_argument("project", nargs="?", type=Path, help="本机已有报告项目文件夹的绝对路径")
    main(parser.parse_args().project)
