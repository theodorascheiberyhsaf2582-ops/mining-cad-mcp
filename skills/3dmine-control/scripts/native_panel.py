"""Optional view controls for the report window. All Tk access stays on its main thread."""
from __future__ import annotations

import math
import re
import tkinter as tk
from tkinter import ttk

from design_project import require


DIRECTIONS = {"默认": "default", "俯视": "plan", "等轴测": "iso", "侧视": "side", "正视": "front"}
BLK_NOTE = "BLK 在 H 版中可能需用 dblock 显示。"


def _inspect(key, limit):
    import native_view
    folder, scene, digest, pinned = key
    info = native_view.inspect(folder, scene, expected_sha256=digest, native_sha256=pinned, limit=limit)
    while info.get("next_offset") is not None:
        offset = info["next_offset"]
        page = native_view.inspect(folder, scene, expected_sha256=digest, native_sha256=pinned,
                                   offset=offset, limit=limit)
        require(offset == len(info["layers"]) and page["layers"] and
                page["source_sha256"] == info["source_sha256"], "图层清单异常，请重新读取。")
        info["layers"].extend(page["layers"])
        info["next_offset"] = page.get("next_offset")
    return info


def _create(key, scene, direction, selection, launch):
    import native_view
    folder, _, digest, pinned = key
    return native_view.create(folder, scene, expected_sha256=digest, native_sha256=pinned,
                              direction=direction, open_in_3dmine=launch, **selection)


def _numbers(info):
    return "　".join(f"{name} {info[k]:,}" for k, name in (
        ("count", "原块"), ("source_count", "筛选前"), ("exposed_quads", "外露矩形"),
        ("points", "点"), ("lines", "线"), ("meshes", "网格"), ("faces", "三角面")
    ) if k in info)


def _preview(info):
    if "model" in info:
        model = info["model"]
        lines = [_numbers(model)]
        for field in ("MAT", "CAT", model["grade"], "Z"):
            attr = model["attributes"][field]
            line = f"{field}　{attr['min']} ～ {attr['max']}"
            if field in ("MAT", "CAT"):
                line += "　常见编号 " + "、".join(str(v["value"]) for v in attr["top"])
            lines.append(line)
        lines.extend((model["notice"], BLK_NOTE))
    else:
        lo, hi = info["bounds_xyz"]
        lines = [_numbers(info["counts"]), "剖切坐标范围（原图单位）"]
        lines.extend(f"{k}　{a} ～ {b}" for k, a, b in zip("XYZ", lo, hi))
    return "\n".join([*lines, info["note"]])


def _number(text, label):
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"请填写有效的{label}。") from None
    require(math.isfinite(value), f"{label}必须为有限数值。")
    return value


def _filters(fields):
    result = {}
    for key, name in (("material", "MAT"), ("category", "CAT")):
        value = fields[key].strip()
        if value:
            codes = re.split(r"[,，、\s]+", value)
            require(all(k.isdecimal() and 1 <= int(k) < 2**31 for k in codes),
                    f"{name} 编号请填正整数，多项用逗号分隔。")
            result[key] = [int(k) for k in codes]
            require(len(set(result[key])) == len(codes), f"{name} 编号重复。")
    for key, name in (("grade", "品位"), ("z", "质心 Z")):
        lo, hi = "min_" + key, "max_" + key
        for field in (lo, hi):
            if fields[field].strip():
                result[field] = _number(fields[field], name)
        require(result.get(lo, -math.inf) <= result.get(hi, math.inf), f"{name}下限不能超过上限。")
    return result


class NativePanel:
    def __init__(self, app, parent):
        self.app = app
        self.frame = app.strip(parent, 7)
        self.frame.columnconfigure(0, weight=1)
        head = app.strip(self.frame, 0)
        self.refresh = self.button(head, "重新读取", self.read)
        self.refresh.pack(side="right")
        self.caption = app.plain(head, "")
        self.caption.pack(side="left", fill="x", expand=True)
        self.visible = False
        self.form = self.key = None
        app.scenes.bind("<<ComboboxSelected>>", self.changed, add="+")
        app.expected.trace_add("write", self.invalidate)

    def button(self, parent, text, action):
        return ttk.Button(parent, text=text, style="Mine.TButton", command=lambda: self.app.guard(action))

    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.visible = True
            self.frame.grid()
            self.app.toggle.configure(text="收起筛选")
            self.app.open_model.configure(text="打开完整场景")
            self.read()

    def hide(self):
        if not self.visible:
            return
        self.visible = False
        self.invalidate()
        self.frame.grid_remove()
        self.app.toggle.configure(text="视图筛选")
        self.app.open_model.configure(text="打开原生设计")

    def invalidate(self, *_):
        self.key = None
        if self.form is not None:
            self.form.destroy()
            self.form = None
        self.caption.configure(text="请重新读取并核对当前场景。")
        self.frame.after_idle(self.app.fit_body)

    def changed(self, event):
        if self.visible:
            self.app.guard(self.read)

    def context(self):
        a = self.app
        idx = a.scenes.current()
        require(a.current and a.native and 0 <= idx < len(a.scene_keys), "请先复核原生工程并选择场景。")
        return a.current, a.scene_keys[idx], a.expected.get().strip() or a.baseline, a.native_sha256

    def read(self):
        self.invalidate()
        key = self.context()
        rows = self.app.native.get("scenes", ())
        limit = max(48, next((r.get("layers", 0) for r in rows if r["key"] == key[1]), 0))

        def done(info):
            require(key == self.context(), "场景或基线有变化，请重新读取。")
            preview = _preview(info)
            self.form = self.app.strip(self.frame, 1, pady=0)
            self.form.columnconfigure(0, weight=1)
            self.entries = {}
            if key[1] == "model":
                self.blocks(info["model"])
            else:
                self.geometry(info["layers"])
            actions = self.app.strip(self.form, 3)
            self.direction = self.combo(actions, "视角", tuple(DIRECTIONS), 7)
            self.button(actions, "生成并打开副本", lambda: self.create(True)).pack(side="right")
            self.button(actions, "生成副本", self.create).pack(side="right", padx=6)
            self.key = key
            self.app.status.set("场景已核对　·　生成副本时会再次复核文件")
            self.app.write(self.app.scenes.get() + "\n" + preview)
            self.frame.after_idle(self.app.fit_body)

        self.app.run("正在复核场景与原始数据", lambda: _inspect(key, limit), done)

    def combo(self, bar, label, values, width):
        self.app.plain(bar, label).pack(side="left")
        widget = ttk.Combobox(bar, state="readonly", values=values, width=width)
        widget.current(0)
        widget.pack(side="left", padx=5)
        return widget

    def entry(self, bar, label, key):
        self.app.plain(bar, label).pack(side="left")
        widget = ttk.Entry(bar, width=9)
        widget.pack(side="left", fill="x", expand=True, padx=5)
        self.entries[key] = widget

    def blocks(self, data):
        self.caption.configure(text=f"原块 {data['count']:,} 格　·　编号用逗号分隔，留空不限")
        line = self.app.strip(self.form, 0)
        self.format = self.combo(line, "输出", ("原块 BLK", "按 MAT 着色外表面 3DP"), 22)
        self.format.bind("<<ComboboxSelected>>", lambda e: self.set_busy(self.app.pending is not None))
        self.entry(line, "MAT", "material")
        self.entry(line, "CAT", "category")
        for row, key, label in ((1, "grade", "品位"), (2, "z", "质心 Z（米）")):
            line = self.app.strip(self.form, row)
            self.entry(line, label + "下限", "min_" + key)
            self.entry(line, "上限", "max_" + key)

    def geometry(self, layers):
        self.caption.configure(text=f"图层 {len(layers)} 个　·　可多选，留空使用全部图层")
        line = self.app.strip(self.form, 0)
        self.names = [item["layer"] for item in layers]
        self.layers = tk.Listbox(line, selectmode="multiple", exportselection=False, height=4, width=24)
        y = ttk.Scrollbar(line, command=self.layers.yview)
        x = ttk.Scrollbar(line, orient="horizontal", command=self.layers.xview)
        self.layers.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        x.pack(side="bottom", fill="x")
        y.pack(side="right", fill="y")
        self.layers.pack(fill="x", expand=True)
        for item in layers:
            self.layers.insert("end", item["layer"] + "　·　" + _numbers(item))
        line = self.app.strip(self.form, 1)
        self.axis = self.combo(line, "剖切轴", ("不剖切", "X", "Y", "Z"), 7)
        self.entry(line, "坐标", "coordinate")
        self.button(line, "清除选层", lambda: self.layers.selection_clear(0, "end")).pack(side="right")

    def set_busy(self, busy):
        if not self.visible:
            return
        self.refresh.configure(state="disabled" if busy else "normal")
        if not self.form or not self.key:
            return
        for bar in self.form.winfo_children():
            for widget in bar.winfo_children():
                if isinstance(widget, (ttk.Entry, ttk.Button, tk.Listbox)):
                    state = "readonly" if isinstance(widget, ttk.Combobox) else "normal"
                    widget.configure(state="disabled" if busy else state)
        if self.key[1] == "model" and self.format.current() == 0:
            self.direction.current(0)
            self.direction.configure(state="disabled")

    def create(self, launch=False):
        key = self.context()
        require(key == self.key, "场景或基线有变化，请重新读取。")
        fields = {k: e.get() for k, e in self.entries.items()}
        scene = key[1]
        direction = DIRECTIONS[self.direction.get()]
        if scene == "model":
            selection = _filters(fields)
            if self.format.current() == 1:
                scene = "block_surface"
            else:
                direction = "default"
        else:
            selection = {}
            names = [self.names[i] for i in self.layers.curselection()]
            require(len(names) <= 128, "最多指定 128 个图层，使用全部图层请清除选层。")
            if names:
                selection["layers"] = names
            if self.axis.current():
                selection.update(section_axis=self.axis.get().lower(),
                                 coordinate=_number(fields["coordinate"], "剖切坐标"))
            else:
                require(not fields["coordinate"].strip(), "请选择剖切轴或清空坐标。")

        def done(result):
            if result.get("launch_failed"):
                label = "工作副本已保留，H 版启动失败"
            elif result.get("exited"):
                label = "H 版启动进程已退出"
            elif launch:
                label = "已请求 H 版打开副本"
            else:
                label = "已生成工作副本，未启动 H 版"
            details = result["details"]
            view = result.get("direction", direction)
            orientation = next((name for name, value in DIRECTIONS.items() if value == view), view)
            title = "按 MAT 着色外表面 3DP" if scene == "block_surface" else self.app.scenes.get()
            if scene != "model":
                title += "　·　" + orientation
            if "section_axis" in selection:
                title += f"　·　{selection['section_axis'].upper()} = {selection['coordinate']}"
            lines = [label, title, _numbers(details), "run_id　" + result["run_id"], "副本　" + result["copy_path"],
                     result["note"], "请在 H 版核对对象与坐标，修改后另存到运行目录外。"]
            if scene == "model":
                lines.append(BLK_NOTE)
            if details.get("surface_note"):
                lines.append(details["surface_note"])
            if details.get("note"):
                lines.append(details["note"])
            self.app.status.set(label)
            self.app.write("\n".join(lines))

        label = "正在复核并生成工作副本" + ("，随后请求 H 版打开" if launch else "")
        self.app.run(label, lambda: _create(key, scene, direction, selection, launch), done)
