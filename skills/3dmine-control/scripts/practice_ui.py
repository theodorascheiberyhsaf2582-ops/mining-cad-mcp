"""3DMine 本地练习助手。自身只处理教学副本与用户选择的导出数据。"""
from __future__ import annotations
from pathlib import Path
import os,sys,subprocess,webbrowser,hashlib,threading,queue,uuid
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
if not sys.path or sys.path[0]!=str(Path(__file__).resolve().parent):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import practice as p
_home=os.environ.get('THREEDMINE_HOME','').strip()
_APPROOT=Path(_home) if _home and Path(_home).is_absolute() and not _home.startswith(('\\\\','//')) else Path(r'D:\3DMine Plus H版免安装程序')
APP=_APPROOT/'bin/nt_x64/VisualMine.exe'
APP_SHA='a5f1999326f1eb46f2af42d4bc51c6f05a4527506e2d5f3c48adf36084d24cc2'
FONT='Microsoft YaHei UI'
INK='#122F38';ACCENT='#066B61';BG='#ECF2F1';CARD='#FFFFFF';MUTE='#496971';GOLD='#995112'
def launch_mine():
    p.require(os.name=='nt','请在装有 3DMine 的 Windows 电脑上打开教学副本。')
    ts=Path(os.environ['SystemRoot'])/'System32/tasklist.exe'
    result=subprocess.run([str(ts),'/FI','IMAGENAME eq VisualMine.exe','/FO','CSV','/NH'],timeout=8,check=True,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if b'"visualmine.exe"' in result.stdout.lower():
        return '3DMine 已启动。请切回原窗口，保存已有工程，再用空图打开本题材料。'
    p.require(APP.is_file() and not APP.is_symlink(),'没有找到此机登记的 H 版程序。请自行启动本机 3DMine，再从空图打开练习副本。')
    with APP.open('rb') as f:
        p.require(hashlib.file_digest(f,'sha256').hexdigest()==APP_SHA,'H 版程序与登记版本不同。请核对安装后手动打开。')
    subprocess.Popen([str(APP)],cwd=APP.parent)
    return '正在打开 H 版。用空图打开练习材料，将结果另存到本轮「提交」目录。'
def put(widget,s):
    widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',s);widget.see('1.0');widget.configure(state='disabled')
def show_dir(folder):
    folder=p.safe_dir(folder)
    p.require(folder.is_dir(),'未找到目录 '+str(folder))
    os.startfile(str(folder))
def words(c):
    rows=[c['task']]
    if c['menus']:rows+=['','可用菜单    '+'   ·   '.join(s.replace('/',' › ') for s in c['menus'])]
    if c['scope']:rows+=['',c['scope']]
    rows+=['','材料清单']+['  '+f for f in c['files']]
    return '\n'.join(rows)
def feedback(record):
    if not record:return '还没有提交。提交读数后可在这里看逐项反馈。\n\n文件与读数可以分开提交。每轮保留历次记录。'
    return p.textreport(record)
class Desk:
    def __init__(self,root,home,initial='P12',library=None):
        self.root=root;self.home=p.rootpath(home)
        self.library=Path(library or p.LOCAL).resolve()
        self.items={c['code']:c for c in p.search()}
        self.code='';self.work=None;self.rows=[];self.drafts={};self.current=[];self.guarding=False
        self.states={};self.busy=None;self.old=[];self.lock=False
        self.q=tk.StringVar(root);self.mode=tk.StringVar(root,value='全部课程')
        self.message=tk.StringVar(root,value='选题后点「开始练习」。未提交的读数切换题目时临时保留。')
        root.title('3DMine 练习助手   /   3dmine-control  ·  2.4')
        w=min(1190,root.winfo_screenwidth()-38);h=min(804,root.winfo_screenheight()-86)
        root.geometry(f'{max(900,w)}x{max(590,h)}');root.minsize(885,585)
        root.option_add('*Font',(FONT,10));root.configure(bg=BG)
        self.palette()
        root.grid_columnconfigure(0,weight=1);root.grid_rowconfigure(1,weight=1)
        head=tk.Frame(root,bg=INK,padx=18,pady=9);head.grid(row=0,column=0,sticky='ew')
        tk.Label(head,text='3DMine   /   练习助手',fg='white',bg=INK,font=(FONT,15,'bold')).pack(side='left')
        self.counter=tk.Label(head,bg=INK,fg='#ACDDCF',font=(FONT,10))
        self.counter.pack(side='left',padx=18)
        self.button(head,'使用说明',lambda:self.resource('练习助手.html')).pack(side='right',padx=3)
        self.button(head,'启动 3DMine',self.mine).pack(side='right',padx=3)
        self.button(head,'刷新进度',self.refresh).pack(side='right',padx=3)
        self.button(head,'我的地质报告',self.my_report,True).pack(side='right',padx=3)
        body=tk.Frame(root,bg=BG);body.grid(row=1,column=0,sticky='nsew',padx=12,pady=(10,0))
        body.grid_columnconfigure(1,weight=1);body.grid_rowconfigure(0,weight=1)
        l=tk.Frame(body,bg=CARD,padx=10,pady=10);l.grid(row=0,column=0,sticky='nsew',padx=(0,10))
        l.columnconfigure(0,weight=1);l.rowconfigure(3,weight=1)
        tk.Label(l,text='选题   /   主课 80   补充 47   综合 1',bg=CARD,fg=INK,font=(FONT,10,'bold'),anchor='w').grid(row=0,column=0,sticky='ew')
        find=tk.Frame(l,bg=CARD);find.grid(row=1,column=0,sticky='ew',pady=(6,4))
        self.search=ttk.Entry(find,textvariable=self.q,width=18);self.search.pack(side='left',expand=True,fill='x')
        self.button(find,'清空',self.clear).pack(side='left',padx=(5,0))
        self.filter=ttk.Combobox(l,state='readonly',textvariable=self.mode,values=['全部课程','V  主课','P  补充','D  综合设计','可核对文件','错题与待核','待订正','待复核','练习中','未开始','有历史记录'])
        self.filter.grid(row=2,column=0,sticky='ew',pady=(0,6))
        frame=tk.Frame(l,bg=CARD);frame.grid(row=3,column=0,sticky='nsew')
        self.tree=ttk.Treeview(frame,columns=('title','state'),selectmode='browse',show='headings',height=10)
        self.tree.heading('title',text='编号 · 名称');self.tree.heading('state',text='进度')
        self.tree.column('title',width=191,stretch=False);self.tree.column('state',width=78,anchor='center',stretch=False)
        bar=ttk.Scrollbar(frame,command=self.tree.yview);self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');self.tree.pack(side='left',fill='both',expand=True)
        self.tree.tag_configure('odd',background='#F2F7F6');self.tree.tag_configure('warn',foreground=GOLD)
        self.tree.tag_configure('done',foreground=ACCENT)
        self.hits=tk.Label(l,text='',anchor='w',bg=CARD,fg=MUTE,font=(FONT,9));self.hits.grid(row=4,column=0,sticky='ew',pady=(7,0))
        exports=tk.Frame(l,bg=CARD);exports.grid(row=5,column=0,sticky='ew',pady=(6,0))
        self.button(exports,'导出全部进度',lambda:self.export(False)).pack(side='left',expand=True,fill='x')
        self.button(exports,'导出错题与待核',lambda:self.export(True)).pack(side='left',padx=(5,0),expand=True,fill='x')
        r=tk.Frame(body,bg=CARD,padx=14,pady=10);r.grid(row=0,column=1,sticky='nsew')
        r.grid_columnconfigure(0,weight=1);r.grid_rowconfigure(2,weight=1)
        self.head=tk.Label(r,text='',wraplength=680,justify='left',anchor='w',fg=INK,bg=CARD,font=(FONT,13,'bold'))
        self.head.grid(row=0,column=0,sticky='ew')
        top=tk.Frame(r,bg=CARD);top.grid(row=1,column=0,sticky='ew',pady=(6,9))
        self.start=self.button(top,'开始练习',self.begin,True);self.start.pack(side='left')
        self.button(top,'重做一轮',self.redo).pack(side='left',padx=4)
        self.button(top,'打开材料',self.material_dir).pack(side='left',padx=1)
        self.button(top,'本轮目录',lambda:show_dir(self.ensure())).pack(side='left',padx=3)
        self.book_btn=self.button(top,'合订本',self.book);self.book_btn.pack(side='left')
        self.extra=self.button(top,'原视频',self.video);self.extra.pack(side='left',padx=3)
        self.button(top,'下一题',self.next).pack(side='right')
        self.tabs=ttk.Notebook(r);self.tabs.grid(row=2,column=0,sticky='nsew')
        self.exercise=self.tab('  任务与作答  ');self.report=self.tab('  核对与订正  ');self.history=self.tab('  往次记录  ')
        self.exercise.columnconfigure(0,weight=1);self.exercise.rowconfigure(0,weight=1)
        self.task=self.paper(self.exercise,6);self.task.grid(row=0,column=0,sticky='nsew')
        mat=tk.Frame(self.exercise,bg=CARD);mat.grid(row=1,column=0,sticky='ew',pady=(6,5))
        self.material=ttk.Combobox(mat,state='readonly',width=20);self.material.pack(side='left',expand=True,fill='x',padx=(0,5))
        self.preview=self.button(mat,'预览图件',self.preview_input);self.preview.pack(side='left',padx=(0,3))
        self.button(mat,'复制材料路径',self.copy_input).pack(side='left')
        self.button(mat,'复制提交目录',self.copy_output).pack(side='left',padx=(4,0))
        self.form=tk.Frame(self.exercise,bg=CARD);self.form.grid(row=2,column=0,sticky='ew',pady=(1,2))
        self.form.columnconfigure(0,weight=1)
        self.rule=tk.Label(self.exercise,text='',bg='#E7F4F1',fg=ACCENT,anchor='w',justify='left',wraplength=600,padx=9,pady=4,font=(FONT,9))
        self.rule.grid(row=3,column=0,sticky='ew',pady=(3,5))
        buttons=tk.Frame(self.exercise,bg=CARD);buttons.grid(row=4,column=0,sticky='ew')
        self.go=self.button(buttons,'核对读数',self.grade,True);self.go.pack(side='left')
        self.auto=self.button(buttons,'核对提交目录',self.saved);self.auto.pack(side='left',padx=4)
        self.browse=self.button(buttons,'选择成果…',self.pick);self.browse.pack(side='left')
        self.button(buttons,'复制给 Codex',self.prompt).pack(side='right')
        self.report_text=self.paper(self.report,6);self.report_text.pack(fill='both',expand=True)
        self.actions(self.report,[('返回订正',self.back,True),('参考值与思路',self.reveal),('预览已交图',self.preview_answer),('打开记录',self.open_logs),('下一题',self.next)])
        self.past=ttk.Combobox(self.history,state='readonly',width=39);self.past.pack(fill='x',pady=(0,6))
        self.past.bind('<<ComboboxSelected>>',lambda e:self.guard(self.older))
        self.history_text=self.paper(self.history,6);self.history_text.pack(fill='both',expand=True)
        self.actions(self.history,[('打开该轮目录',self.open_old),('回当前练习',self.back,True)])
        self.line=tk.Label(root,textvariable=self.message,bg=BG,fg=MUTE,anchor='w',padx=16,pady=6,font=(FONT,9))
        self.line.grid(row=2,column=0,sticky='ew')
        self.task.bind('<Configure>',self.fit)
        self.q.trace_add('write',lambda *args:self.filter_list())
        self.filter.bind('<<ComboboxSelected>>',lambda e:self.filter_list())
        self.tree.bind('<<TreeviewSelect>>',self.selected)
        self.tree.bind('<Double-1>',lambda e:self.guard(self.begin))
        self.search.bind('<Return>',self.first)
        root.bind('<Control-f>',lambda e:self.search.focus_set())
        root.bind('<F5>',lambda e:self.guard(self.refresh))
        root.bind('<Control-Return>',lambda e:self.guard(self.grade) if self.tabs.index('current')==0 else None)
        self.tabs.bind('<<NotebookTabChanged>>',lambda e:self.guard(self.fill_past) if self.tabs.index('current')==2 else None)
        self.refresh_all();self.select(initial)
    def my_report(self):
        import project_ui
        existing=getattr(self,'report_desk',None)
        if existing is not None and existing.root.winfo_exists():
            existing.root.deiconify()
            existing.root.lift()
            return
        self.report_desk=project_ui.main(self.root)
    def palette(self):
        st=ttk.Style(self.root)
        if 'clam' in st.theme_names():st.theme_use('clam')
        st.configure('.',font=(FONT,10),foreground=INK,background=CARD)
        st.configure('TButton',font=(FONT,9),background=BG,foreground=INK,borderwidth=0,padding=(8,6),width=0)
        st.map('TButton',background=[('active','#D2E9E3')],foreground=[('disabled','#86A19F')])
        st.configure('Go.TButton',background=ACCENT,foreground='white',font=(FONT,10,'bold'))
        st.map('Go.TButton',background=[('active','#094F4B')],foreground=[('active','white')])
        st.configure('TNotebook',background=CARD,borderwidth=0,tabmargins=(0,0,0,0))
        st.configure('TNotebook.Tab',background=BG,foreground=MUTE,padding=(6,4))
        st.map('TNotebook.Tab',background=[('selected',ACCENT)],foreground=[('selected','white')])
        st.configure('Treeview',rowheight=29,background=CARD,fieldbackground=CARD,font=(FONT,9),borderwidth=0)
        st.configure('Treeview.Heading',font=(FONT,9,'bold'),background=BG,foreground=MUTE)
        st.map('Treeview',background=[('selected',ACCENT)],foreground=[('selected','white')])
        st.configure('TEntry',padding=4);st.configure('TCombobox',padding=3)
    def tab(self,name):
        tab=tk.Frame(self.tabs,bg=CARD,padx=3,pady=6);self.tabs.add(tab,text=name);return tab
    def paper(self,parent,n):
        return ScrolledText(parent,font=(FONT,10),width=20,height=n,wrap='char',state='disabled',relief='flat',bg='#F6F9F8',fg=INK,padx=10,pady=7,spacing1=1,spacing3=2,cursor='arrow')
    def button(self,parent,name,cmd,go=False):
        return ttk.Button(parent,text=name,style='Go.TButton' if go else 'TButton',command=lambda:self.guard(cmd))
    def actions(self,parent,buttons):
        bar=tk.Frame(parent,bg=CARD);bar.pack(fill='x',pady=(9,0))
        for args in buttons:self.button(bar,*args).pack(side='left',padx=(0,5))
    def guard(self,fn):
        try:return fn()
        except Exception as e:
            self.message.set(str(e)[:100]);messagebox.showwarning('请检查练习',str(e),parent=self.root)
    def fit(self,e):
        a=max(365,e.width-15)
        self.head.configure(wraplength=a);self.rule.configure(wraplength=a-12)
        for label,edit,unit in self.rows:label.configure(wraplength=max(210,a-194))
    def refresh_all(self):
        self.states={code:'未开始' for code in self.items}
        if self.home.is_dir():
            for d in self.home.iterdir():
                if d.name in self.items:
                    try:self.states[d.name]=p.status_one(d.name,self.home)['status']
                    except (ValueError,OSError):self.states[d.name]='记录待核'
        self.filter_list()
    def filter_list(self):
        m=self.mode.get();query=self.q.get().strip()
        if len(query)==2 and query[0].upper() in 'VPD' and query[1] in '123456789':query=query[0]+'0'+query[1]
        matches=p.search(query,m[0] if m in ('V  主课','P  补充','D  综合设计') else '',m=='可核对文件')
        ids=[]
        for c in matches:
            code=c['code'];status=self.states.get(code,'未开始')
            if m in ('待订正','待复核','练习中','未开始') and status!=m:continue
            if m=='错题与待核' and status not in p.NEEDS_REVIEW:continue
            if m=='有历史记录' and status=='未开始':continue
            ids.append(code)
        self.lock=True
        try:
            self.tree.delete(*self.tree.get_children());self.current=ids
            for i,code in enumerate(ids):
                c=self.items[code];s=self.states[code]
                self.tree.insert('','end',iid=code,values=(code+'  '+c['title'],s),tags=('odd' if i%2 else 'even','warn' if s in p.NEEDS_REVIEW else 'done' if s in ('读数通过','双项通过') else 'plain'))
            if self.code in ids:self.tree.selection_set(self.code);self.tree.see(self.code)
            cc=list(self.states.values())
            self.counter.configure(text=f'已开始 {len(cc)-cc.count("未开始")}    双项通过 {cc.count("双项通过")}    错题与待核 {sum(cc.count(s) for s in p.NEEDS_REVIEW)}')
            self.hits.configure(text=f'{len(ids)} 题    按课号或主题搜索，回车选首题' if ids else '没有匹配项，试试缩短关键词')
        finally:self.lock=False
    def clear(self):
        self.mode.set('全部课程');self.q.set('');self.search.focus_set()
    def selected(self,event=None):
        sel=self.tree.selection()
        if not self.lock and sel and sel[0]!=self.code:self.guard(lambda:self.select(sel[0]))
    def first(self,event):
        if self.current:self.select(self.current[0])
        return 'break'
    def next(self):
        if self.current:
            idx=(self.current.index(self.code)+1)%len(self.current) if self.code in self.current else 0
            self.select(self.current[idx])
        else:self.clear()
    def save_cache(self):
        if not self.code:return
        key=(self.code,self.work.name if self.work else '')
        vals=[e.get() for _,e,_ in self.rows]
        if vals!=self.filled:self.drafts[key]=vals
        elif key in self.drafts:del self.drafts[key]
    def select(self,code,cache=True):
        if cache:self.save_cache()
        c=self.items[code]
        work=None;old=None
        if self.states[code] not in ('未开始','记录待核'):
            try:
                work=p.session(code,self.home);old=p.latest(work)
                if self.states[code]!=(old or {}).get('status','练习中'):
                    self.states[code]=(old or {}).get('status','练习中')
                    self.filter_list()
            except (ValueError,OSError,KeyError,TypeError,IndexError,AttributeError,RecursionError):
                self.states[code]='记录待核';work=None;self.filter_list()
        self.code=code;self.work=work;self.tabs.select(self.exercise)
        if code in self.current and self.tree.selection()!=(code,):
            self.tree.selection_set(code);self.tree.see(code)
        self.head.configure(text=code+'   '+c['group']+'  /  '+c['title'])
        self.book_btn.configure(text='合订本 p.'+str(c['pages'][0]))
        self.start.configure(text='继续练习' if work else '开始练习')
        self.extra.configure(text='生成方案' if code=='D01' else '原视频',state='disabled' if code=='D01' and self.busy else 'normal')
        self.preview.configure(text='方案目录' if code=='D01' else '预览图件',state='normal' if code=='D01' or any(s.lower().endswith('.dxf') for s in c['files']) else 'disabled')
        put(self.task,words(c))
        self.material['values']=c['files'];self.material.current(0)
        for w in self.form.winfo_children():w.destroy()
        self.rows=[]
        answers=(old or {}).get('numbers') or {}
        self.filled=[r['answer'] for r in answers.get('items',[])] or ['']*len(c['questions'])
        vals=self.drafts.get((code,work.name if work else ''),self.filled)
        for i,(text,unit) in enumerate(c['questions']):
            label=tk.Label(self.form,text=f'{i+1}   '+text,bg=CARD,fg=INK,anchor='w',justify='left',wraplength=max(260,self.task.winfo_width()-200))
            label.grid(row=i,column=0,sticky='ew',padx=(0,5),pady=2)
            edit=ttk.Entry(self.form,font=(FONT,10),width=14)
            edit.grid(row=i,column=1,sticky='e',pady=2)
            if i<len(vals):edit.insert(0,vals[i])
            u=tk.Label(self.form,text=unit or '数值',bg=CARD,fg=MUTE,width=7,anchor='w',font=(FONT,9))
            u.grid(row=i,column=2,sticky='w',padx=(4,0));self.rows.append((label,edit,u))
        self.rule.configure(text=('可交文件    '+c['file_rule']) if c['file_rule'] else '本题核对读数。按上方要求操作，保留自己的图件或计算过程。')
        state='normal' if c['file_rule'] else 'disabled'
        self.browse.configure(state=state,text='选择四表…' if code in p.tables.DRILL else '选择成果…')
        self.auto.configure(state=state)
        put(self.report_text,feedback(old))
        self.message.set(code+'    '+self.states[code]+'    '+(str(work) if work else '点「开始练习」准备材料。也可以直接填读数提交。') if self.states[code]!='记录待核' else '这份旧记录无法读取，请重做一轮。旧文件保留。')
        if self.states[code]=='待复核':
            self.message.set(code+'    文件待复核    '+old['evidence']['review_reason']+'    请查看「核对与订正」。')
    def refresh(self):
        self.save_cache();self.refresh_all();self.select(self.code,cache=False)
        if self.states[self.code] not in ('待复核','记录待核'):
            self.message.set('已同步本机进度。当前题 '+self.code+'    '+self.states[self.code]+'    '+str(self.home))
    def export(self,wrong):
        title='错题与待核' if wrong else '全部学习进度'
        dest=filedialog.asksaveasfilename(parent=self.root,title='导出'+title+'（仅最新轮次，另存为新文件）',
            initialdir=str(self.home if self.home.is_dir() else self.home.parent),
            initialfile=title+'-'+p.dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'.csv',
            filetypes=[('CSV 表格','*.csv')],defaultextension='.csv')
        if dest:
            result=p.export_progress(self.home,Path(dest),wrong=wrong)
            self.refresh()
            self.message.set(f"已导出{title}，共 {result['rows']} 题    {result['path']}")
    def ensure(self):
        if self.work is not None:
            if p.session(self.code,self.home)!=self.work:
                raise ValueError('Codex 已新开一轮。请先按 F5 同步，再核对本轮。')
            return self.work
        self.work=p.begin(self.code,self.home)
        self.states[self.code]=p.status_one(self.code,self.home)['status'];self.filter_list()
        self.start.configure(text='继续练习')
        self.message.set('材料已准备好    '+str(self.work))
        return self.work
    def begin(self):
        self.ensure();self.tabs.select(self.exercise)
        self.message.set('已准备材料。复制路径到 3DMine 或点「打开材料」。成果另存至「提交」。')
        self.rows[0][1].focus_set()
    def redo(self):
        if self.states[self.code]=='未开始':self.begin();return
        self.save_cache()
        self.work=p.begin(self.code,self.home,redo=True);self.states[self.code]='练习中'
        self.filter_list();self.select(self.code,cache=False);self.begin()
    def input_path(self):
        name=self.material.get();p.require(name in self.items[self.code]['files'],'请先选择材料')
        f=self.ensure()/'材料'/p.relative(name);p.safe_dir(f)
        p.require(f.is_file(),'缺少材料，点「重做一轮」可以恢复一份新副本。');return f
    def material_dir(self):show_dir(self.input_path().parent)
    def clip(self,value,msg):
        self.root.clipboard_clear();self.root.clipboard_append(str(value));self.message.set(msg)
    def copy_input(self):
        f=self.input_path()
        how={'.blk':'H 版按块体模型打开。','.csv':'按题意作为表格或数据库源。','.3dm':'在空图中打开地表。','.3ds':'在空图中打开原生线。'}.get(f.suffix.lower(),'请在空图中打开或导入。')
        self.clip(f,'已复制 '+f.name+' 的路径。'+how)
    def copy_output(self):
        f=self.ensure()/'提交';self.clip(f,'已复制「提交」目录。将成果另存到这里，再点「核对提交目录」。')
    def pick(self):
        w=self.ensure();dw=w/'提交';code=self.code
        if code in p.tables.DRILL:
            file=filedialog.askdirectory(parent=self.root,initialdir=str(dw),mustexist=True,title='选择含完整四表的目录')
        else:
            types=[('质心 TXT','*.txt')] if code in ('P21','P22','D01') else [('CSV 或质心 TXT','*.csv *.txt')] if code in ('P28','V41') else [('成果 CSV','*.csv')] if code in p.tables.MAP else [('DXF 图件','*.dxf')]
            file=filedialog.askopenfilename(parent=self.root,initialdir=str(dw),filetypes=types,title='选择 '+code+' 成果')
        if file:self.check(file=Path(file))
    def saved(self):self.check(file=p.find_return(self.code,self.ensure()))
    def grade(self):
        values=[e.get().strip() for _,e,_ in self.rows]
        for j,v in enumerate(values):
            if not v:self.rows[j][1].focus_set();raise ValueError(f'请先填写第 {j+1} 项。文件也可单独核对。')
        self.check(answers=values)
    def check(self,answers=None,file=None):
        w=self.ensure()
        info=p.submit(self.code,self.home,answers,file,w.name);self.states[self.code]=info['status']
        if answers is not None:
            self.filled=list(answers)
            self.drafts.pop((self.code,w.name),None);self.drafts.pop((self.code,''),None)
        self.filter_list();put(self.report_text,feedback(info));self.tabs.select(self.report)
        self.message.set('本次已保存    '+self.code+'    '+info['status']+'    '+str(w/'记录'))
        return info
    def back(self):
        self.tabs.select(self.exercise);info=p.latest(self.work) if self.work else None
        for i,r in enumerate(((info or {}).get('numbers') or {}).get('items',[])):
            label,edit,_=self.rows[i];label.configure(fg=ACCENT if r['ok'] else GOLD)
        bad=next((i for i,r in enumerate(((info or {}).get('numbers') or {}).get('items',[])) if not r['ok']),0)
        ent=self.rows[bad][1];ent.focus_set();ent.select_range(0,'end')
    def reveal(self):
        w=self.ensure();info=p.latest(w);ref=p.solution(self.code,self.home,w.name)
        lines=['参考值与思路','']
        for j,v in enumerate(ref,1):
            lines+=['{}. {}    {} {}   （±{}）'.format(j,v['label'],v['value'],v['unit'],v['tolerance']),v['method'],'']
        put(self.report_text,'\n'.join(lines)+'\n'+feedback(info))
    def open_logs(self):show_dir(self.ensure()/'记录')
    def fill_past(self):
        self.old=[];names=[]
        for i,f in enumerate(p.attempts(self.code,self.home)):
            records=p.records(f)
            if not records:self.old.append((f,None));names.append(f.name+'   未提交')
            for rec in records:
                self.old.append((f,rec));names.append(f.name+'    '+rec.stem[0:22])
        self.past['values']=names
        if names:self.past.current(0);self.older()
        else:self.past.set('');put(self.history_text,'当前题尚无历史记录。')
    def older(self):
        k=self.past.current()
        if k<0:return
        f,rec=self.old[k]
        try:
            p.validate_round(self.code,f)
            text=feedback(p.read_record(f,rec)) if rec else '本轮未提交。'
        except (ValueError,OSError,KeyError,TypeError,IndexError,AttributeError,RecursionError) as exc:
            text='记录待核。'+str(exc)
        put(self.history_text,text)
    def open_old(self):
        k=self.past.current();p.require(k>=0,'没有选中的轮次。');show_dir(self.old[k][0])
    def prompt(self):
        code=self.code
        if code=='D01':
            msg=f'请用 $3dmine-control 在 {self.home} 继续 D01 青岚综合练习。先查已有轮次和方案，若还没有试算就运行 model D01，给我新方案和 H 版导入用的质心路径。等我提交读数或回导 TXT 再批改。'
        elif self.work:
            msg=f'请用 $3dmine-control 查看我在 {self.home} 的 {code} 练习，轮次 {self.work.name}。请先查看已有记录，检查本轮「提交」目录的成果，指出具体差异和下一步，暂时不要直接告诉我答案。'
        else:msg=f'请用 $3dmine-control 开始 {code}，练习目录 {self.home}。给我材料和操作步骤，等我交读数或成果再核对，先不公布答案。'
        self.clip(msg,'已复制对话指令，粘贴到 Codex 就能接着练。')
    def mine(self):self.message.set(launch_mine())
    def resource(self,name,page=None):
        path=self.library/name
        if name==p.BOOK and not path.is_file():
            chosen=filedialog.askopenfilename(parent=self.root,title='请选择一体包「教程」目录中的合订本 PDF',
                                              filetypes=[('合订本 PDF','*.pdf')])
            if not chosen:return
            path=p.safe_dir(chosen)
            p.require(path.is_file() and path.suffix.lower()=='.pdf','请选择合订本 PDF。')
            if path.name==p.BOOK:self.library=path.parent
        if not path.is_file():
            messagebox.showinfo('练习助手','先选课号并开始练习，打开材料目录或复制材料路径。\n在 3DMine 用空图打开副本，结果另存到提交目录。\n填写读数后核对。支持的题还可交导出的文件。\n\n离线合订本和说明见完整教程包。',parent=self.root);return
        uri=path.as_uri()+('#page='+str(int(page)) if page else '')
        if not webbrowser.open_new_tab(uri):os.startfile(str(path))
    def book(self):self.resource(p.BOOK,self.items[self.code]['pages'][0])
    def view(self,f,folder):
        from view_dxf import build
        f=p.safe_dir(f)
        p.require(f.is_file() and f.suffix.lower()=='.dxf' and 0<f.stat().st_size<=p.MAX,'请选择本课的 DXF 文件。')
        html=p.safe_dir(folder)/('图形预览-'+uuid.uuid4().hex[:8]+'.html')
        build(f,html)
        os.startfile(str(html))
        self.message.set('已生成本地预览。用 3DMine 核对实际图层、闭合状态与保存结果。')
    def preview_input(self):
        if self.code=='D01':
            work=self.ensure()
            paths=sorted((d for d in work.glob('方案-*') if d.is_dir() and (d/'index.html').is_file()),key=lambda d:d.stat().st_mtime,reverse=True)
            p.require(bool(paths),'先点「生成方案」。')
            show_dir(paths[0]);return
        self.view(self.input_path(),self.ensure())
    def preview_answer(self):
        w=self.ensure();b=(p.latest(w) or {}).get('evidence') or {}
        p.require(b.get('hashes') and Path(b['source']).suffix.lower()=='.dxf','本轮还没有可预览的 DXF 记录。')
        p.require(not b.get('review_reason'),'文件待复核，请重新提交。')
        f=p.safe_dir(b.get('current_source',b['source']))
        p.require(f.is_file() and f.stat().st_size<=p.MAX and p.sha(f.read_bytes())==b['hashes'].get(f.name),'文件已移动或有修改，请重新提交。')
        self.view(f,w)
    def model(self):
        p.require(not self.busy,'青岚正在生成，请稍候。')
        w=self.ensure();self.busy=w
        self.extra.configure(state='disabled')
        self.message.set('正在从青岚报告、设计条件和配套表生成方案。可以切换到其他题。')
        results=queue.Queue()
        def work():
            try:results.put((p.design.generate(p,self.home,w.name),None))
            except Exception as e:results.put((None,str(e)))
        def done():
            if results.empty():
                self.root.after(300,done);return
            val,err=results.get()
            self.busy=None;self.extra.configure(state='normal')
            if err:
                self.message.set('青岚方案未生成，请查看提示。');messagebox.showwarning('青岚教学案',err,parent=self.root);return
            self.message.set('D01 已生成。点「方案目录」打开本轮成果。')
            if self.code=='D01' and w==self.work:
                put(self.task,val['summary']+'\n\n在方案目录打开 index.html。H 版质心文件位于「成果 / 04_原块」。\n\n'+words(self.items['D01']))
                show_dir(Path(val['folder']))
        threading.Thread(target=work,daemon=True).start()
        self.root.after(300,done)
    def video(self):
        if self.code=='D01':return self.model()
        from urllib.parse import urlsplit
        url=self.items[self.code]['url'];u=urlsplit(url)
        p.require(u.scheme=='https' and u.hostname in ('www.bilibili.com','bilibili.com'),'请从合订本查阅原视频。')
        webbrowser.open_new_tab(url)
def main(home=None,code='P12',library=None):
    root=tk.Tk()
    app=Desk(root,home or p.DEF_HOME,p.course_id(code),library)
    root.mainloop()
    return app
if __name__=='__main__':main()

