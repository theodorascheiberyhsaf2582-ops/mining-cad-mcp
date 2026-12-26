"""Local report window. Only explicit inputs are read, each run has a new folder."""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

import project_check
import project_inputs as src
import project_workbench as desk
from design_project import require

FONT = "Microsoft YaHei UI"
INK, ACCENT, BG, CARD, MUTE = "#15383e", "#05675f", "#edf3f1", "#ffffff", "#496369"
REPORTS = [("地质资料", "*.docx *.xlsx *.pdf *.txt *.csv *.tsv"), ("所有文件", "*.*")]
SPECIAL = [("已核对的配置", "*.json")]
INTRO = """先选地质报告，再按资料用途添加附件。

仅有地质报告时，直接运行「资料预检」或「生成新一轮」。条件不足会生成问题清单和空白补表。

设计任务书另存为独立文件时，选「设计条件」添加。只有主报告本身包含经核实的设计条件时，才勾选左侧相应选项。

预检只读文件。生成时保留原件，在新目录中核查、计算和登记移交基线。用「载入上轮」复用已核对的输入，补充资料后另建一轮。

本工具不向外部发送文件。模型和图表供专业复核，原生导入、回导及签审需另行完成。"""


def round_name():
    return datetime.now().strftime("项目-%Y%m%d-%H%M%S-%f")[:-3]


class Workbench:
    def __init__(self, root, parent=None):
        self.root = root
        self.rows = []
        self.buttons = []
        self.controls = []
        self.pending = None
        self.messages = queue.Queue()
        self.current = None
        self.preview = None
        self.round = tk.StringVar(root, value=round_name())
        self.parent = tk.StringVar(root, value=str(parent or Path.home() / "Documents" / "3DMine项目"))
        self.role = tk.StringVar(root, value=src.ROLES["basis"])
        self.basic = tk.BooleanVar(root)
        self.combined = tk.BooleanVar(root)
        self.grade = tk.StringVar(root, value="GRADE")
        self.rounding = tk.BooleanVar(root)
        self.expected = tk.StringVar(root)
        self.status = tk.StringVar(root, value="尚未选取报告")
        root.title("3DMine　/　我的地质报告　·　2.3")
        root.configure(bg=BG)
        root.geometry(f"{min(1170, max(930, root.winfo_screenwidth()-50))}x{min(792, max(615, root.winfo_screenheight()-80))}")
        root.minsize(930, 610)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.rowconfigure(1, weight=1)
        root.columnconfigure(0, weight=1)
        self.style()
        header = tk.Frame(root, bg=INK, padx=18, pady=12)
        header.grid(row=0, column=0, sticky="ew")
        tk.Label(header, text="3DMine   /   我的地质报告", bg=INK, fg=CARD,
                 font=(FONT, 15, "bold")).pack(side="left")
        self.btn(header, "使用说明", lambda: self.write(INTRO)).pack(side="right")
        self.btn(header, "载入上轮", self.load_round).pack(side="right", padx=7)
        self.btn(header, "比较两轮", self.diff).pack(side="right")
        body = tk.Frame(root, bg=BG)
        body.grid(row=1, column=0, sticky="nsew", padx=12, pady=11)
        body.columnconfigure(0, weight=11, uniform="main")
        body.columnconfigure(1, weight=10, uniform="main")
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=CARD, padx=14, pady=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        left.rowconfigure(4, weight=1)
        left.columnconfigure(0, weight=1)
        self.title(left, "01   本轮资料", 0)
        bar = self.strip(left, 1)
        self.btn(bar, "选地质报告", self.add_report, True).pack(side="left")
        self.combo = ttk.Combobox(bar, width=12, font=(FONT, 10), values=list(src.ROLES.values())[1:],
                                  state="readonly", textvariable=self.role)
        self.combo.pack(side="left", fill="x", expand=True, padx=6)
        self.btn(bar, "添加", self.add_other).pack(side="left")
        self.btn(bar, "移除", self.remove).pack(side="left", padx=(6, 0))
        self.tick(left, "主报告已含经核实的设计条件", self.combined, 2)
        self.label(left, "文件按用途列入。选中后点击「移除」只会移出本轮清单。", 3)
        panel = self.strip(left, 4, pady=(4, 6))
        self.listing = ttk.Treeview(panel, columns=("role", "name"), show="headings",
                                    selectmode="extended", height=5, style="Mine.Treeview")
        self.listing.heading("role", text="用途")
        self.listing.heading("name", text="文件名")
        self.listing.column("role", width=120, stretch=False)
        self.listing.column("name", width=200)
        self.listing.tag_configure("stripe", background="#edf6f3")
        scroll = ttk.Scrollbar(panel, command=self.listing.yview)
        self.listing.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.listing.pack(fill="both", expand=True)
        self.listing.bind("<<TreeviewSelect>>", self.selection)
        options = self.strip(left, 5)
        self.plain(options, "品位列名").pack(side="left")
        self.entry(options, self.grade, width=9).pack(side="left", padx=(6, 9))
        self.checkbox(options, "仅基础成果，省略 Word 和 PDF", self.basic).pack(side="left")
        self.title(left, "02   新一轮输出", 6)
        location = self.strip(left, 7)
        self.entry(location, self.parent).pack(side="left", fill="x", expand=True)
        self.btn(location, "选上级目录", self.choose_parent).pack(side="right", padx=(5, 0))
        line = self.strip(left, 8)
        self.plain(line, "新目录名").pack(side="left")
        self.entry(line, self.round).pack(side="left", fill="x", expand=True, padx=(8, 0))
        start = self.strip(left, 9, pady=(9, 0))
        self.btn(start, "资料预检", self.inspect).pack(side="left", fill="x", expand=True)
        self.btn(start, "生成新一轮", self.build, True).pack(side="left", fill="x", expand=True, padx=(8, 0))
        right = tk.Frame(body, bg=CARD, padx=14, pady=12)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        self.title(right, "03   预检与成果", 0)
        self.output = ScrolledText(right, wrap="word", width=24, height=8, font=(FONT, 10),
                                   bg="#f3f7f6", fg=INK, relief="flat", padx=11, pady=10, spacing3=4)
        self.output.grid(row=1, column=0, sticky="nsew", pady=(7, 6))
        self.write(INTRO)
        bar = self.strip(right, 2)
        self.open_page = self.btn(bar, "打开成果首页", lambda: self.open_file("index.html"), True)
        self.open_page.pack(side="left", fill="x", expand=True)
        self.open_dir = self.btn(bar, "项目目录", self.open_file)
        self.open_dir.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.title(right, "04   移交与回导", 3)
        self.label(right, "复查时选项目根目录，H 回导 TXT 另存于该目录外。", 4)
        digest = self.strip(right, 5)
        self.plain(digest, "外存基线摘要（可选）").pack(side="left")
        self.entry(digest, self.expected).pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.tick(right, "H 品位仅四位小数（已核实导出精度）", self.rounding, 6)
        tools = self.strip(right, 7, pady=(6, 0))
        self.btn(tools, "复查项目", self.verify).pack(side="left", fill="x", expand=True)
        self.btn(tools, "核对 H 回导", lambda: self.verify(True)).pack(side="left", fill="x", expand=True, padx=(6, 0))
        footer = tk.Frame(root, bg=INK, padx=15, pady=7)
        footer.grid(row=2, column=0, sticky="ew")
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=100)
        self.progress.pack(side="right")
        tk.Label(footer, textvariable=self.status, bg=INK, fg="#d3eeea",
                 font=(FONT, 9), width=2, anchor="w").pack(side="left", fill="x", expand=True)
        self.set_busy(False)

    def style(self):
        st = ttk.Style(self.root)
        if isinstance(self.root, tk.Tk) and "clam" in st.theme_names():
            st.theme_use("clam")
        st.configure("Mine.TButton", font=(FONT, 9), background=BG, foreground=INK, borderwidth=0,
                     width=0, padding=(8, 6))
        st.map("Mine.TButton", background=[("active", "#d5eae3")], foreground=[("disabled", "#839595")])
        st.configure("Accent.Mine.TButton", font=(FONT, 10, "bold"), background=ACCENT, foreground=CARD)
        st.map("Accent.Mine.TButton", background=[("active", "#064d47")], foreground=[("active", CARD)])
        st.configure("Mine.Treeview", font=(FONT, 10), rowheight=max(24, int(self.root.winfo_fpixels("15p")) + 6))
        st.configure("Mine.Treeview.Heading", font=(FONT, 9, "bold"))

    def strip(self, parent, row, pady=(4, 4)):
        frame = tk.Frame(parent, bg=CARD)
        frame.grid(row=row, column=0, sticky="nsew", pady=pady)
        return frame

    def plain(self, parent, text):
        return tk.Label(parent, text=text, font=(FONT, 9), fg=MUTE, bg=CARD, anchor="w")

    def label(self, parent, text, row):
        self.plain(parent, text).grid(row=row, sticky="ew", pady=1)

    def title(self, parent, text, row):
        tk.Label(parent, text=text, bg=CARD, fg=INK, font=(FONT, 12, "bold"),
                 anchor="w").grid(row=row, sticky="ew", pady=(6 if row else 0, 2))

    def entry(self, parent, var, width=12):
        w = ttk.Entry(parent, textvariable=var, font=(FONT, 10), width=width)
        self.controls.append(w)
        return w

    def checkbox(self, parent, text, var):
        w = tk.Checkbutton(parent, text=text, variable=var, fg=INK, bg=CARD, anchor="w",
                           activebackground=CARD, font=(FONT, 9), padx=0, pady=3)
        self.controls.append(w)
        return w

    def tick(self, parent, text, var, row):
        self.checkbox(parent, text, var).grid(row=row, sticky="ew")

    def btn(self, frame, title, action, primary=False):
        b = ttk.Button(frame, text=title, style=("Accent." if primary else "") + "Mine.TButton",
                       command=lambda: self.guard(action))
        self.buttons.append(b)
        return b

    def guard(self, action):
        try:
            if self.pending is None:
                action()
        except Exception as exc:
            self.error(exc)

    def write(self, msg):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", msg)
        self.output.configure(state="disabled")
        self.output.see("1.0")

    def error(self, exc):
        self.status.set("请核对提示后再试。")
        self.write("操作未完成\n\n" + str(exc) + "\n\n原件未改动。若已生成部分文件，请保留本次目录，重试时改用新的轮次名。")

    def set_busy(self, busy):
        for item in self.buttons + self.controls:
            item.configure(state="disabled" if busy else "normal")
        self.combo.configure(state="disabled" if busy else "readonly")
        if busy:
            self.progress.start(22)
        else:
            self.progress.stop()
            if not self.current:
                for item in (self.open_page, self.open_dir):
                    item.configure(state="disabled")

    def run(self, label, fn, done):
        require(self.pending is None, "当前任务仍在进行。")
        self.set_busy(True)
        self.status.set(label)
        self.write(label + "…\n请保留窗口，完成后会显示结果。")
        self.pending = done
        def work():
            try:
                self.messages.put(("done", fn()))
            except Exception as e:
                self.messages.put(("error", e))
        threading.Thread(target=work, daemon=False).start()
        self.root.after(90, self.listen)

    def listen(self):
        while self.pending is not None:
            try:
                key, value = self.messages.get_nowait()
            except queue.Empty:
                self.root.after(90, self.listen)
                return
            if key == "progress":
                self.status.set(value)
                continue
            done, self.pending = self.pending, None
            if key == "error":
                self.error(value)
            else:
                self.guard(lambda: done(value))
            self.set_busy(False)

    def sync_rows(self):
        self.listing.delete(*self.listing.get_children())
        for i, (role, file) in enumerate(self.rows):
            self.listing.insert("", "end", iid=str(i), values=(src.ROLES[role], Path(file).name),
                                tags=("stripe",) if i % 2 else ())
        self.preview = None
        self.current = None
        self.set_busy(False)
        self.status.set(f"已列入 {len(self.rows)} 份文件　·　选中行可看完整路径")
        self.write("资料清单已更新。请核对文件用途和版本，再点「资料预检」。\n\n" +
                   "\n".join(f"{src.ROLES[key]}　{p.name}" for key, p in self.rows))

    def selection(self, event=None):
        selected = self.listing.selection()
        if selected and not self.pending:
            self.status.set(str(self.rows[int(selected[0])][1]))

    def add_report(self):
        file = filedialog.askopenfilename(parent=self.root, title="选择本轮地质报告", filetypes=REPORTS)
        if file:
            if self.rows and any(k == "report" and p != Path(file) for k, p in self.rows):
                if not messagebox.askyesno("更换主报告", "更换主报告会清空窗口中的附件选择，原文件不受影响。继续吗？",
                                           parent=self.root):
                    return
                self.rows = []
                self.combined.set(False)
                self.grade.set("GRADE")
            self.rows = [("report", Path(file))] + [r for r in self.rows if r[0] != "report"]
            self.sync_rows()

    def add_other(self):
        key = next(k for k, v in src.ROLES.items() if v == self.role.get())
        filters = SPECIAL if key in src.SPECIAL else ([("所有文件", "*.*")] if key == "support" else REPORTS)
        dialog = dict(parent=self.root, title="选择" + self.role.get(), filetypes=filters)
        if key in src.MANY:
            files = filedialog.askopenfilenames(**dialog)
        else:
            require(not any(k == key for k, _ in self.rows), "已存在该用途的文件，请先移除旧项。")
            files = [filedialog.askopenfilename(**dialog)]
        selected = [(key, Path(file)) for file in files if file]
        if selected:
            names = [p.name.casefold() for k, p in self.rows + selected]
            require(len(names) == len(set(names)), "文件重名或重复。请核对用途，确保名称互不相同。")
            self.rows += selected
            self.sync_rows()

    def remove(self):
        indexes = set(map(int, self.listing.selection()))
        require(indexes, "请选中要移出清单的行。")
        if any(self.rows[i][0] == "report" for i in indexes):
            self.combined.set(False)
        self.rows = [item for i, item in enumerate(self.rows) if i not in indexes]
        self.sync_rows()

    def choose_parent(self):
        folder = filedialog.askdirectory(parent=self.root, title="指定存放新一轮的上级目录")
        if folder:
            self.parent.set(folder)

    def settings(self, need_out=False):
        out = None
        if need_out:
            name = self.round.get().strip()
            base = self.parent.get().strip()
            require(name and name not in (".", "..") and Path(name).name == name
                    and "\\" not in name and "/" not in name and ":" not in name, "请填写新目录名，不要包含路径。")
            require(base and Path(base).is_absolute(), "请指定本地上级目录。")
            out = src.check_target(Path(base) / name)
        return src.arguments(self.rows, combined=self.combined.get(), basic=self.basic.get(),
                             grade=self.grade.get(), out=out)

    def inspect(self):
        opts = self.settings()
        def done(data):
            self.preview = data
            self.write(desk.preflight_result(data))
            self.status.set("资料预检完成　·　未写入项目目录")
        self.run("正在检查资料与映射", lambda: src.preflight(opts), done)

    def build(self):
        opts = self.settings(True)
        prior = self.preview
        self.current = None
        def done(data):
            self.current = Path(data["root"])
            self.round.set(round_name())
            self.expected.set("")
            self.write(desk.report_result(data))
            self.status.set(f"已保存　{self.current}　·　{project_check.LABEL[data['status']]}")
        self.run("创建新项目", lambda: desk.build(opts, previous_check=prior,
                    progress=lambda msg: self.messages.put(("progress", msg))), done)

    def pick(self, title):
        base = self.current or Path(self.parent.get())
        kwargs = {"parent": self.root, "title": title}
        if base.is_absolute() and not base.drive.startswith("\\") and base.is_dir():
            kwargs["initialdir"] = base
        return filedialog.askdirectory(**kwargs)

    def load_round(self):
        folder = self.pick("载入上轮　·　请选择含本轮资料.json 的项目目录")
        if not folder:
            return
        def done(opts):
            self.rows = list(src.items(opts))
            self.parent.set(str(Path(folder).parent))
            self.round.set(round_name())
            self.combined.set(opts.combined)
            self.grade.set(opts.grade)
            self.basic.set(opts.basic)
            self.expected.set("")
            self.sync_rows()
            self.current = Path(folder)
            self.status.set("已载入上轮副本　·　添加或移除资料后另建一轮")
        self.run("检查旧版本及资料副本", lambda: src.reload_inputs(folder), done)

    def checked(self, data):
        self.write(data["summary"] + "\n\n" + "\n\n".join(data["details"]))
        self.status.set(data["summary"])

    def diff(self):
        a = self.pick("先选前一轮项目")
        if not a:
            return
        b = self.pick("再选后一轮项目")
        if b:
            self.run("核对两轮资料与任务变化", lambda: desk.compare(a, b), self.checked)

    def verify(self, with_file=False):
        folder = self.pick("请选择含状态.json 和移交基线.json 的项目根目录")
        if not folder:
            return
        h = None
        if with_file:
            h = filedialog.askopenfilename(parent=self.root, title="选包外 H 版原块回导 TXT",
                                           filetypes=[("H 回导", "*.txt")])
            if not h:
                return
        decimals = 4 if h and self.rounding.get() else None
        digest = self.expected.get().strip() or None
        def done(data):
            self.current = Path(folder) if data["ok"] else None
            self.checked(data)
        self.run("正在核对版本及已声明的成果", lambda: project_check.check(
            folder, h_export=h, grade_decimals=decimals, expected_sha256=digest), done)

    def open_file(self, rel=""):
        require(self.current, "请先生成项目或通过移交复查。")
        target = src.rs._local(self.current / rel)
        require(target.is_file() if rel else target.is_dir(), "请重新核对项目位置。")
        os.startfile(str(target))

    def close(self):
        if self.pending is not None:
            self.status.set("正在处理，请在本轮结束后关闭。")
        else:
            self.root.destroy()


def main(parent=None):
    root = tk.Toplevel(parent) if parent else tk.Tk()
    ui = Workbench(root)
    if parent is None:
        root.mainloop()
    return ui


if __name__ == "__main__":
    main()
