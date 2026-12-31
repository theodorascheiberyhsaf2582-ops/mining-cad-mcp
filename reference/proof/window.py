"""Local, single-purpose printer proof window. It never reads the clipboard at startup."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import ctypes
import math
import os
import sys
import tkinter as tk
from tkinter import filedialog, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheets as p
import brief

FAMILY = "Microsoft YaHei UI"
PANEL = "#f0f5f6"
BORDER = "#d8e2e7"
DARK = "#113347"
MUTED = "#526979"
TEAL = "#006960"
LIGHT = "#e1f4ee"
WHITE = "#ffffff"
INDEX = {k+"    "+p.rule(k)["label"]:k for k in p.SEQUENCE}


class Activation:
    """One auto-reset event per tool location in the local Windows session."""
    def __init__(self, identity):
        self.owner = True
        self.handle = None
        if os.name != "nt":
            return
        from ctypes import wintypes as w
        api = self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateEventW.argtypes = [ctypes.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
        api.CreateEventW.restype = w.HANDLE
        api.SetEvent.argtypes = [w.HANDLE]
        api.SetEvent.restype = w.BOOL
        api.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        api.WaitForSingleObject.restype = w.DWORD
        api.CloseHandle.argtypes = [w.HANDLE]
        api.CloseHandle.restype = w.BOOL
        name = "Local\\MinePenProof-" + p.sha256(identity.encode()).hexdigest()[:32]
        ctypes.set_last_error(0)
        self.handle = api.CreateEventW(None, False, False, name)
        result = ctypes.get_last_error()
        if not self.handle:
            raise ctypes.WinError(result)
        self.owner = result != 183  # ERROR_ALREADY_EXISTS
        if not self.owner and not api.SetEvent(self.handle):
            err = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(err)

    def raised(self):
        return bool(self.handle and self.owner and self.api.WaitForSingleObject(self.handle,0) == 0)

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def write(parent, doc):
    """Create a fresh directory on every export. Never accept filenames from JSON."""
    spec = p.extract(doc)
    bundle = p.create_files(doc)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"试笔-{spec['sheet']}-{stamp}"
    parent = parent.resolve(strict=True)
    p.need(parent.is_dir(), "选择已有文件夹。")
    for i in range(1000):
        out = parent/(name if not i else name+f"-{i}")
        try:
            out.mkdir()
        except FileExistsError:
            continue
        break
    else:
        raise FileExistsError("输出目录重名。")
    for file, body in bundle.items():
        p.need(Path(file).name == file and file.endswith((".pdf",".dxf",".json")), "输出名异常。")
        with (out/file).open("xb") as f:
            f.write(body)
        p.need((out/file).read_bytes() == body, "文件复核失败。")
    return out, p.sha256(bundle["proof.pdf"]).hexdigest()


class Window:
    def __init__(self, root, activation=None):
        self.root = root
        self.activation = activation
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.output = None
        self.doc = None
        self.spec = None
        self.origin = None
        self.filter = tk.BooleanVar(root, value=False)
        self.chosen = set()
        self.px = max(1., min(root.winfo_fpixels("1i")/96, 2.5))
        sc = self.sc
        root.title("生成试笔图 · 矿山工作台")
        root.configure(bg=PANEL)
        root.option_add("*Font",(FAMILY,10))
        root.option_add("*TCombobox*Listbox.font",(FAMILY,10))
        width = min(sc(1120),root.winfo_screenwidth()-sc(40))
        height = min(sc(790),root.winfo_screenheight()-sc(80))
        root.geometry(f"{width}x{height}")
        root.minsize(min(width,sc(815)),min(height,sc(560)))
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.columnconfigure(0,weight=1)
        root.rowconfigure(3,weight=1)
        header = self.bar(0, DARK, 0, 0)
        self.label(header,"矿山工作台   /   出图",fg="#abd8d2",bg=DARK,size=10).pack(side="left",padx=(sc(25),sc(16)),pady=sc(17))
        self.label(header,"生成试笔图",fg=WHITE,bg=DARK,size=15,bold=True).pack(side="left")
        self.label(header,"A3 横向     /     离线",fg="#c9e8ec",bg=DARK,size=10).pack(side="right",padx=sc(25))
        row = self.bar(1, WHITE, 16, (14,0))
        box = tk.Frame(row,bg=WHITE)
        box.pack(fill="x",padx=sc(16),pady=(sc(12),sc(7)))
        self.open_button = self.button(box,"打开核对表",self.open_file)
        self.paste_button = self.button(box,"粘贴整页 JSON",self.paste,True)
        self.open_button.pack(side="left",padx=(0,sc(8)))
        self.paste_button.pack(side="left")
        self.examples = ttk.Combobox(box,values=list(INDEX),state="readonly",width=23,font=(FAMILY,10))
        self.examples.set("选择虚构图种")
        self.examples.pack(side="right",padx=(sc(9),0),ipady=sc(4))
        self.examples.bind("<<ComboboxSelected>>",self.sample)
        self.label(box,"试用样例",size=10,fg=MUTED).pack(side="right")
        self.hint = self.label(row,"从「CAD 出图 → 出图核对 → 供 AI 复核」复制彩色整页 JSON。只读画笔，不读取项目。",size=10,fg=MUTED)
        self.hint.pack(anchor="w",padx=sc(16),pady=(0,sc(11)))
        meta = self.bar(2,WHITE,16,(12,0))
        self.title = self.label(meta,"等待核对表",size=12,bold=True)
        self.title.pack(side="left",padx=(sc(16),sc(12)),pady=sc(12))
        self.total = self.label(meta,"",size=10,fg=MUTED)
        self.total.pack(side="left")
        self.issues = tk.Checkbutton(meta, text="只看换档或同组",variable=self.filter,command=self.refresh,
                                     font=(FAMILY,10),bg=WHITE,fg=DARK,activebackground=LIGHT,selectcolor=WHITE)
        self.issues.pack(side="right",padx=sc(14))
        table = self.bar(3,WHITE,16,0)
        table.columnconfigure(0,weight=1)
        table.rowconfigure(1,weight=1)
        self.thead = tk.Canvas(table,height=sc(33),highlightthickness=0,bg="#e8eff2")
        self.thead.grid(row=0,column=0,sticky="ew")
        self.canvas = tk.Canvas(table,bg=WHITE,highlightthickness=0,takefocus=True)
        scroll = ttk.Scrollbar(table,orient="vertical",command=self.canvas.yview)
        scroll.grid(row=0,column=1,rowspan=2,sticky="ns")
        self.canvas.grid(row=1,column=0,sticky="nsew")
        self.canvas.configure(yscrollcommand=scroll.set,yscrollincrement=sc(18))
        self.canvas.bind("<Configure>",self.draw)
        self.canvas.bind("<Button-1>",self.toggle_row)
        self.canvas.bind("<Escape>",self.reset_selection)
        self.canvas.bind("<MouseWheel>",lambda e:self.canvas.yview_scroll(-int(e.delta/120)*3,"units"))
        for key,direction in [("<Next>",1),("<Prior>",-1)]:
            self.canvas.bind(key,lambda e,n=direction:self.canvas.yview_scroll(n,"pages"))
        self.note = self.label(table,"",fg=MUTED,size=9)
        self.note.grid(row=2,column=0,sticky="ew",padx=sc(15),pady=sc(8))
        self.bottom = self.bar(4,WHITE,16,(12,14))
        self.save = self.button(self.bottom,"选择目录并生成",self.export,True)
        self.save.pack(side="right",padx=sc(14),pady=sc(14))
        self.view = self.button(self.bottom,"查看 PDF",self.view_pdf)
        self.view.pack(side="right")
        self.copy = self.button(self.bottom,"复制笔样",self.copy_pens)
        self.copy.pack(side="right",padx=sc(8))
        self.status = self.label(self.bottom,"",fg=MUTED,size=10)
        self.status.pack(side="left",fill="x",expand=True,padx=sc(14))
        self.status.bind("<Configure>",lambda e:self.status.configure(wraplength=max(70,e.width-4)))
        self.set_enabled(True)
        self.refresh()
        self.message("选择图种试用或导入一张核对表。粘贴内容只在本机处理。")
        if activation:
            root.after(250,self.poll)

    def sc(self,n):
        return int(round(n*self.px))

    def bar(self,row,color,x,y):
        box = tk.Frame(self.root,bg=color)
        box.grid(row=row,column=0,sticky="nsew",padx=self.sc(x),
                 pady=tuple(self.sc(i) for i in y) if isinstance(y,tuple) else self.sc(y))
        return box

    def label(self,box,text,fg=DARK,bg=WHITE,size=10,bold=False):
        return tk.Label(box,text=text,bg=bg,fg=fg,font=(FAMILY,size,"bold" if bold else "normal"),
                        anchor="w",justify="left",borderwidth=0,padx=0,pady=0)

    def button(self,box,text,cmd,main=False):
        return tk.Button(box,text=text,command=cmd,font=(FAMILY,10,"bold"),bg=TEAL if main else "#e9f0f3",
                         fg=WHITE if main else DARK,relief="flat",cursor="hand2",bd=0,
                         activebackground="#00544d" if main else "#cde4e4",
                         activeforeground=WHITE if main else DARK,padx=self.sc(15),pady=self.sc(7))

    def message(self,text,problem=False):
        self.status.configure(text=text,fg=p.AMBER if problem else TEAL)

    def poll(self):
        if self.activation and self.activation.raised() and not self.root.grab_current():
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        self.root.after(250,self.poll)

    def set_enabled(self,enabled):
        self.open_button.configure(state="normal" if enabled else "disabled")
        self.paste_button.configure(state="normal" if enabled else "disabled")
        self.examples.configure(state="readonly" if enabled else "disabled")
        self.save.configure(state="normal" if enabled and self.doc is not None else "disabled")
        self.view.configure(state="normal" if enabled and self.output else "disabled")
        self.copy.configure(state="normal" if enabled and brief.visible(self.spec,self.filter.get()) else "disabled")
        self.issues.configure(state="normal" if enabled else "disabled")

    def accept(self,load,origin="本机"):
        if self.pending is not None:
            return False
        try:
            doc = load()
            if type(doc) is dict and doc.get("mono") is True:
                self.message("这是黑白表，请切换到彩色预览后再复制整页 JSON。原记录未变。",True)
                return False
            if type(doc) is dict and doc.get("schema") == "mining-cad-preset/1":
                self.message("这是样式。请先在工作台试用，再复制整页彩色核对表。原记录未变。",True)
                return False
            spec = p.extract(doc)
        except (tk.TclError,KeyError,ValueError,TypeError,OverflowError,RecursionError,AttributeError,OSError):
            self.message("无法读取，请使用 r14 同版彩色整页 JSON，文件不超过 2 MiB。原记录未变。",True)
            return False
        self.doc,self.spec,self.origin = doc,spec,origin
        self.filter.set(False)
        self.output = None
        if origin!="虚构":
            self.examples.set("选择虚构图种")
        self.refresh()
        self.set_enabled(True)
        count = 2+math.ceil(len(spec["samples"])/p.UPPER)
        self.message(f"共 {count} 页。前两页是校准和教学示例，第 3 页起为当前画笔。可以点行多选后复制。")
        return True

    def sample(self,event=None):
        tag = INDEX.get(self.examples.get())
        if tag:
            self.accept(lambda:p.read(p.AI/"checks"/(tag+".json")),"虚构")

    def open_file(self):
        value = filedialog.askopenfilename(parent=self.root,title="选择彩色整页核对表",
                                           filetypes=[("JSON 核对表","*.json")])
        if value:
            self.accept(lambda:p.read(Path(value)))

    def paste(self):
        def read_text():
            text = self.root.clipboard_get()
            p.need(len(text) <= 2*1024**2,"内容过长。")
            return p.decode(text.strip().encode("utf-8"))
        self.accept(read_text)

    def copy_pens(self):
        if self.pending is not None or not self.doc:
            return
        try:
            packet = brief.select(self.doc,self.filter.get(),self.chosen)
            n = packet["count"]
            if not n:
                self.message("筛选后没有笔样。剪贴板未变。",True)
                return
            text = p.json_file(packet).decode("utf8")
        except (KeyError,TypeError,AttributeError,OverflowError,RecursionError,ValueError,OSError):
            self.message("笔样绑定有误，请核对原表。剪贴板未变。",True)
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            self.message("无法写入剪贴板，请稍后重试。",True)
            return
        self.message(f"已复制 {n} 支笔的 JSON，可粘贴给 AI。不含坐标、项目名或自定义文字。")

    def toggle_row(self,event):
        if self.pending is not None:
            return
        rows = brief.visible(self.spec,self.filter.get())
        i = int(self.canvas.canvasy(event.y)//self.sc(52))
        if 0 <= i < len(rows):
            self.canvas.focus_set()
            self.chosen.symmetric_difference_update([rows[i]["key"]])
            self.selection_changed()

    def reset_selection(self,event=None):
        if self.pending is None:
            self.chosen.clear()
            self.selection_changed()

    def selection_changed(self):
        if self.spec:
            self.copy.configure(text="复制选中" if self.chosen else "复制笔样")
            shown = len(brief.visible(self.spec,self.filter.get()))
            self.message(f"选中 {len(self.chosen)} 支。再点取消，Esc 清空选择。导出仍含全部笔样。" if self.chosen else
                         f"点击行可选多支笔。未选时复制当前列表的 {shown} 支。导出仍含全部笔样。")
            self.draw()

    def refresh(self):
        self.chosen.clear()
        self.copy.configure(text="复制笔样")
        self.canvas.yview_moveto(0)
        self.set_enabled(self.pending is None)
        if self.spec:
            s = self.spec
            rows = s["samples"]
            delta = sum(x["width_mm"]!=x["cad_mm"] for x in rows)
            self.title.configure(text=self.origin+"  /  "+s["sheet"]+"  "+s["title"])
            self.total.configure(text=f'{len(rows)} 笔样    {delta} 换档    {len(s["same_gray_cad"])} 组同笔')
            self.note.configure(text=f'点行多选，未选时复制列表。筛选会清空选择。跳过 {sum(s["skipped"].values())} 个图层。同字母表示黑白 CAD 同笔。按 A3 原大核实。')
            skipped = s["skipped"]
            if skipped.get("dxf_mixed") or skipped.get("dxf_precision"):
                self.note.configure(text=f'跳过 {sum(skipped.values())} 个图层，含 CAD 多档 {skipped.get("dxf_mixed",0)} 项、精度不符 {skipped.get("dxf_precision",0)} 项。详情见 proof.json。点行可多选。',fg=p.AMBER)
            else:
                self.note.configure(fg=MUTED)
            self.selection_changed()
            return
        else:
            self.note.configure(text="同组字母表示不同原笔在黑白 CAD 中显示为相同笔样。请另核符号和方向。")
        self.draw()

    def draw(self,event=None):
        c,head = self.canvas,self.thead
        c.delete("all")
        head.delete("all")
        width = max(self.sc(690),getattr(event,"width",c.winfo_width()))
        col = [int(width*n) for n in (.017,.216,.392,.542,.64,.735,.83,.94)]
        def label(target,x,y,name,color=DARK,size=10,bold=False):
            return target.create_text(x,y,text=name,anchor="w",fill=color,font=(FAMILY,size,"bold" if bold else "normal"))
        for x,txt in zip(col,["图层","原色","工作台黑白","线型","PDF","CAD","色号","组"]):
            label(head,x,self.sc(16),txt,MUTED,9,True)
        rows = brief.visible(self.spec,self.filter.get())
        if not rows:
            label(c,col[0],self.sc(46),"当前没有换档或同组的画笔。" if self.doc else "先选择图种或打开核对表。",MUTED,11)
            c.configure(scrollregion=(0,0,width,self.sc(98)))
            return
        rh = self.sc(52)
        for i,pen in enumerate(rows):
            y = rh*(i+.5)
            if pen["key"] in self.chosen:
                c.create_rectangle(0,i*rh,width,(i+1)*rh,fill=LIGHT,outline="")
                c.create_rectangle(0,i*rh,self.sc(5),(i+1)*rh,fill=TEAL,outline="")
            c.create_line(0,(i+1)*rh,width,(i+1)*rh,fill=BORDER)
            label(c,col[0],y-self.sc(9),pen["label"],DARK,10,True)
            label(c,col[0],y+self.sc(10),pen["key"],MUTED,8)
            for start,end,gray in [(col[1],col[2]-self.sc(25),False),(col[2],col[3]-self.sc(24),True)]:
                self.swatch(start,end,y,pen,gray)
            label(c,col[3],y,p.ink_label(pen),MUTED,9)
            pdf = p.number_mm(pen["width_mm"])
            label(c,col[4],y,pdf,DARK,8 if len(pdf)>6 else 10)
            changed = pen["cad_mm"]!=pen["width_mm"]
            label(c,col[5],y,p.number_mm(pen["cad_mm"]),p.AMBER if changed else DARK,10,changed)
            label(c,col[6],y,pen["color"].upper(),MUTED,9)
            label(c,col[7],y,pen.get("same_gray_cad",""),TEAL,10,True)
            if pen["key"] in self.chosen:
                label(c,width-self.sc(24),y,"✓",TEAL,10,True)
        c.configure(scrollregion=(0,0,width,rh*len(rows)))

    def swatch(self,a,b,y,pen,gray):
        c = self.canvas
        col = pen["gray" if gray else "color"]
        w = max(1,self.sc(pen["width_mm"]*4))
        if "radius_mm" in pen:
            fill = pen.get("gray_fill" if gray else "fill") or ""
            x = (a+b)*.5
            r = min(self.sc(17),max(self.sc(4),self.sc(pen["radius_mm"]*5)))
            points = p.plot.SYMBOLS.get(pen["symbol"])
            if not points:
                c.create_oval(x-r,y-r,x+r,y+r,outline=col,fill=fill,width=w)
            else:
                c.create_polygon([(x+r*dx,y+r*dy) for dx,dy in points],outline=col,fill=fill,width=w)
        else:
            spacing = tuple(min(250,max(1,self.sc(n*4))) for n in pen["dash_mm"])
            c.create_line(a,y,b,y,width=w,fill=col,dash=spacing,capstyle="round")

    def export(self):
        if self.pending is not None or not self.doc:
            return
        folder = filedialog.askdirectory(parent=self.root,title="选择保存位置，试笔图会写入新的子文件夹",mustexist=True)
        if not folder:
            return
        self.set_enabled(False)
        self.output = None
        self.message("正在制图并重新读取文件…")
        self.pending = self.executor.submit(write, Path(folder), self.doc)
        self.root.after(80,self.check)

    def check(self):
        if not self.pending.done():
            self.root.after(80,self.check)
            return
        try:
            self.output = self.pending.result()
            self.message("已核对 PDF 和 DXF，保存在 "+str(self.output[0]))
        except Exception:
            self.message("生成失败，请检查图表、字体、保存权限和空间。请勿使用未生成完整的目录。",True)
        finally:
            self.pending = None
            self.set_enabled(True)

    def view_pdf(self):
        if self.output and not self.pending:
            try:
                folder,checksum = self.output
                path = folder/"proof.pdf"
                p.need(path.resolve(strict=True)==path and path.is_file() and path.stat().st_size<128*1024**2
                       and p.sha256(path.read_bytes()).hexdigest()==checksum,"文件已变化。")
                os.startfile(str(path))
            except (ValueError,OSError):
                self.message("文件已变化、已移动或没有 PDF 阅读器。请在保存目录检查。", True)

    def close(self):
        if self.pending is not None:
            self.message("正在输出，请等文件核对完成后再关闭。")
            return
        self.executor.shutdown(wait=False)
        self.root.destroy()


def main():
    signal = Activation(str(p.HERE).casefold())
    try:
        if not signal.owner:
            return
        root = tk.Tk()
        root.withdraw()
        Window(root,signal)
        root.deiconify()
        root.mainloop()
    finally:
        signal.close()


if __name__ == "__main__":
    main()
