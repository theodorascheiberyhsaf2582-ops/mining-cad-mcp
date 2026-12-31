"""MCP Apps resource and typed operations for versioned native-file exchange."""
from __future__ import annotations
from pathlib import Path
import sys
import mine_link as L
import sync_roads as R
import sync_store as S

MIME="text/html;profile=mcp-app"
TITLE="矿山模型工作台"
OPEN="open_mining_desk"
UI="mining_desk_request"
BASE=L.BASE/"mining-cad"/"scripts"

def app():
    if str(BASE) not in sys.path:sys.path.insert(0,str(BASE))
    import desk_api
    L.need(Path(desk_api.__file__).resolve()==BASE/"desk_api.py","请安装同一版本的矿山模型工作台。")
    return desk_api

def details(server):
    if server.desk is None:server.desk=app().Desk(server.work,practice_root=getattr(server,"home",None))
    return server.desk

def configure(server,a,groups):
    server.desk=None
    server.ui_uri=None
    tools={}
    name=a.NAME
    sha=a.string("上一步核对的完整 SHA-256。",64,pattern=r"^[a-fA-F0-9]{64}$")
    pair=dict(session=name,revision=sha)
    reason=a.string("变更说明或设计依据。实际项目编辑必填。",256)
    simple=dict(type="number")
    if "mine3d" in groups:
        import report_chain, section_inputs
        tools.update(report_chain.schemas(a))
        tools.update(section_inputs.schemas(a))
        uri=server.ui_uri=app().resource()[0]
        import cad_ai
        a.need(Path(cad_ai.__file__).resolve()==BASE/"cad_ai.py","请安装同一版本的制图工具。")
        tools.update(cad_ai.schemas(a))
        axis=dict(type="integer",minimum=1,description="按风路 ID 定位一段井巷，V088 对应 88。")
        tools[OPEN]=a.tool(TITLE,"在对话打开工作台。example=yunxiu 打开全矿原图，example=linxi_air 打开林溪三组风量对照与读图练习。可与 example 或 session 一起传 airway_id 定位。project 可直接查看已有报告成果。云岫会话可传 follow_revision 在全矿中跟随已发布版。传 session、revision、live_revision、airway_id 进入即时联动。打开不创建会话，不自动连接原生软件或开启保存监听。",
                           dict(session=name,road=name,project=name,airway_id=axis,revision=sha,live_revision=sha,
                                follow_revision=dict(sha,description="同一云岫教学会话的当前版本摘要，跟随已发布版本。可带实体风路号。"),
                                example=a.string("只读案例，不能与 session、project 或 road 同传。",16,enum=["yunxiu","linxi_air"])))
        tools[OPEN].update(title=TITLE,_meta={"ui":{"resourceUri":uri,"visibility":["model","app"]},
            "openai/ui":{"entrypoints":[{"type":"global"},{"type":"thread"}]},"openai/outputTemplate":uri})
        tools[UI]=a.tool("工作台交互","仅用于工作台内部交互。",
                        dict(action=a.string("界面操作。",24),body=a.string("单行 JSON 对象。",65536)),["action"],writes=True)
        tools[UI]["_meta"]={"ui":{"visibility":["app"]}}
        tools["sync_status"]=a.tool("检查副本与版本","无会话时列出项目和可用批次。指定会话时检查软件副本，返回 revision、ticket、差异和冲突。仅本机文件级同步。",
            dict(session=name,include=a.flag("包含模型和历史明细。"),verify=a.flag("同时核查来源与版本文件。"),
                 airway_id=dict(axis,description="在已发布版本中核对单段参数、三端编号和相邻段。可用 revision_no 查历史版，当前工作副本的待处理改变另列 pending。与 audit=true 或 include=true 互斥。"),
                 audit=a.flag("逐版核查全部历史。"),revision_no=dict(type="integer",minimum=1,description="只读某个历史版本。")))
        tools["sync_open_h"]=a.tool("用 3DMine H 版打开联用副本",
            "仅在用户明确要求时调用。检查当前会话与工程后启动本机 H 版，打开工作副本，不打开封存文件或任意路径。启动不代表已导入，需核对界面。",
            dict(pair,open_in_3dmine=a.flag("已明确要求打开本机 H 版窗口。")),
            ["session","revision","open_in_3dmine"],writes=True)
        tools["sync_create"]=a.tool("建立联用会话","选 example 建云岫可编辑副本，或 demo=true 建星岚教学，或提供原联用批次与独立清单摘要。三者互斥。新建不继承存档风量。",
            dict(session=name,demo=a.flag("使用星岚教学风网。"),batch=name,expected_sha256=sha,
                 example=a.string("yunxiu_physical 含 238 条实体轴线。yunxiu_air 含 196 条共用轴线与 3 条通风边界。yunxiu_west 是同源西翼调坡加宽预设，初值为零。",20,
                                  enum=["yunxiu_physical","yunxiu_air","yunxiu_west"])),["session"],writes=True)
        tools["sync_watch"]=a.tool("启停保存监听","经用户明确选择后启停此 MCP 进程的保存监听。只处理本会话的约定副本。无心跳 120 秒后暂停，常驻请用桌面版。",
            dict(session=name,enabled=a.flag("true 开启，false 暂停。")),["session","enabled"],writes=True)
        tools["sync_edit"]=a.tool("修改联用模型","按风路号编辑一个字段，发布新版本。长度只限可调自由端。坐标按东、北、高，单位 m。旧存档风量失效。",
            dict(pair,airway_id=dict(type="integer",minimum=1),field=a.string("编辑字段。",16,
                 enum=["length_m","width_m","height_m","k_kg_m3","start_m","end_m"]),
                 value=dict(description="数值或节点三维坐标。",anyOf=[simple,dict(type="array",items=simple,minItems=3,maxItems=3)]),
                 reason=reason),["session","revision","airway_id","field","value"],writes=True)
        version=dict(type="integer",minimum=1,maximum=999999)
        fields={k:tools["sync_edit"]["inputSchema"]["properties"][k] for k in ("airway_id","field","value")}
        edits=dict(type="array",description="按风路号列出字段及新值。端点按东、北、高给出三维坐标。",minItems=1,maxItems=250,
                   items=dict(type="object",properties=fields,required=list(fields),additionalProperties=False))
        page=dict(offset=dict(type="integer",minimum=0,maximum=250),limit=dict(type="integer",minimum=1,maximum=50))
        seq=dict(type="array",minItems=1,maxItems=64,uniqueItems=True,
                 items=a.string("节点原始编号，用字符串表示。",128),
                 description="按行进顺序排列的相邻节点，单个节点可查全部接入方向。")
        import sync_live_api
        tools.update(sync_live_api.schemas(a,pair,sha,axis,edits,reason))
        tools["sync_route_lesson"]=a.tool("图上改线实训与核对",
            "不带参数列出 8 道教学实训。指定 code 获取题干及 sync_create 的选模参数。"
            "带 session 和 revision 复核当前已存结果，加 changes 则核对未写入的草案。按原配模型逐项检查，另列误改，不提交。",
            dict(pair,code=a.string("图上实训编号 G01 至 G08。",3,pattern="^G0[1-8]$"),changes=edits))
        tools["sync_route"]=a.tool("查井巷路线与坡度",
            "按已保存的节点顺序查看逐段方位、沿线水平距离、高差、坡度和相邻段。方向按输入次序，单节点查询接入风路。允许指定历史版。",
            dict(pair,nodes=seq,revision_no=version),["session","revision","nodes"])
        tools["sync_route_preview"]=a.tool("预演井巷平移、调坡和断面",
            "对当前矩形联用工程的连续实体路线在内存重建。shift 给 delta_m，grade 给 grade_pct，interpolate 固定两端高程，section 给宽或高。"
            "返回 edits 和 preview_sha256。以 edits 作为 changes 用 sync_preview 核查，确认后用 sync_fork 或 sync_batch 落实。",
            dict(pair,nodes=seq,mode=a.string("一次一种调整。",16,enum=["shift","grade","interpolate","section"]),
                 delta_m=dict(type="array",items=simple,minItems=3,maxItems=3,description="东、北、高增量，单位 m。"),
                 grade_pct=dict(type="number",description="首点高程不动。按水平距离累计，沿选点方向上升为正，填 2 表示 2%。"),
                 width_m=dict(type="number",description="所选各段新宽度，m。"),
                 height_m=dict(type="number",description="所选各段新高度，m。")),
            ["session","revision","nodes","mode"])
        alignment = dict(tools["sync_route_preview"]["inputSchema"]["properties"])
        del alignment["session"]
        alignment["preview_sha256"] = sha
        tools[OPEN]["description"] += "可原样传 sync_route 或 sync_route_preview 返回的 open_args，直接定位路线或打开未写入的改线草案。"
        tools[OPEN]["inputSchema"]["properties"]["alignment"] = dict(type="object", properties=alignment,
                required=["nodes","revision"], additionalProperties=False,
                description="配合 session。只使用路线查询或预演返回的完整定位参数，不能与其他定位条件合用。")
        qty=dict(pair,revision_no=version,solidcraft=a.flag("显式要求时用本机核验版 SolidCraft CLI 对封存总装的临时副本做干涉和布尔合并。"))
        tools["sync_quantities"]=a.tool("复核井巷交叠与合并体积",
            "按 3DMine 工程断面环复核分段、接头、多重覆盖和合并体积。只读封存版本，当前工作副本须无待交接保存。"
            "默认 summary。可选 segments、overlaps、unlinked、multi、contacts 分页，可用 airway_id 筛选。segments、overlaps 和 multi 可按节点号精确查询。未核定结算量。",
            dict(qty,airway_id=axis,node=a.string("端点编号字符串。交体须全部分段共用该节点。",96),view=a.string("要查看的计量表。",12,
                enum=["summary","segments","overlaps","unlinked","multi","contacts"]),
                offset=dict(type="integer",minimum=0,maximum=500000),limit=dict(type="integer",minimum=1,maximum=30)),
            ["session","revision"])
        tools["sync_quantity_report"]=a.tool("导出井巷几何量复核表",
            "按同一版本和 solidcraft 选项重算，核对 sync_quantities 的 quantity_sha256。新建离线交汇图、表格、原始计量数据和清单。",
            dict(qty,quantity_sha256=sha),["session","revision","quantity_sha256"],writes=True)
        import sync_f5
        ref=dict(pair,run_id=a.string("本轮会话复测编号。",28,pattern=sync_f5.X.RUN),task_sha256=sha)
        observed=a.string("实机观察记录，默认 unknown。仅记录已观察的事实。",24,
                          enum=["unknown","reopened",*sync_f5.STOPS])
        tools["sync_f5_prepare"]=a.tool("从联用会话准备 F5 复测",
            "仅对当前干净版本的闭合风网复制零初值与显式地表条件。无软件启动或按键。保存返回的 run_id 和 task_sha256。",
            pair,list(pair),writes=True)
        tools["sync_f5_check"]=a.tool("核对会话复测存档",
            "读取本轮独立文件夹中的 F5.vsm，复核风路标识、坐标、轴向、风量和压力。"
            "如有 Reopen.vsm 则比较两次风量。返回文件证据及通过时的 review_sha256。不能证明已在原软件重算。",
            dict(ref,observation=observed,**page),list(ref))
        tools["sync_f5_accept"]=a.tool("接收已核对的 VSM 存档读数",
            "明确接收后用同一组复测参数和 review_sha256 建立当前会话新版本，更新工作副本。"
            "几何不变，保留旧版和独立试算。只标为文件读数。实际项目需要注明依据。",
            dict(ref,observation=observed,review_sha256=sha,reason=reason),[*ref,"review_sha256"],writes=True)
        airfile=a.string("当前工作区相对路径，指向按来源版本填写并保存的 .docx。",512)
        tools["sync_air_template"]=a.tool("导出通风补充表",
            "从精确矩形的报告会话新建一份 Word 空表及原模型对照表。只有明确选用林溪教学 B 时提供 example=linxi。",
            dict(pair,example=a.string("林溪教学补充条件。",12,enum=["linxi"])),list(pair),writes=True)
        tools["sync_air_preview"]=a.tool("预览报告井巷的补充风网",
            "不传 file 时列出端点和是否可用林溪练习。传表时只读核对边界、方向、长度和独立试算。"
            "按 offset、limit 查看风路。通过后取得 preview_sha256，不代表 Ventsim 已重算。",
            dict(pair,file=airfile,**page),list(pair))
        inputs=dict(pair,file=airfile,new_session=name,preview_sha256=sha,
                    variant=a.string("physical 仅保留实体，air 含外部计算边界。每次创建一个新会话。",8,
                                     enum=["physical","air"]))
        tools["sync_air_fork"]=a.tool("按通风补充表另建方案",
            "新建实体井巷或通风方案。相同来源版本与补充表可分别派生并传递共用几何。旧会话和原报告保持不变。",
            inputs,list(inputs),writes=True)
        comparison=dict(pair,from_no=version,to_no=version,other_session=name,other_revision=sha)
        share=dict(pair,target_session=name,target_revision=sha)
        rule=dict(key=a.string("预览返回的冲突字段 key。",256),
                  use=a.string("取来源几何或保留目标几何。",6,enum=["source","target"]))
        decisions=dict(type="array",minItems=0,maxItems=750,
            items=dict(type="object",properties=rule,required=list(rule),additionalProperties=False))
        tools["sync_share_preview"]=a.tool("核对共用几何",
            "从 session 向 target_session 传递几何的只读预览。限同一封存来源、同组通风补充表派生方案或云岫实体与通风。"
            "两边均用当前版本。冲突逐项给 decisions 后重新预览。只在 ready 时返回 preview_sha256。",
            dict(share,decisions=decisions,offset=dict(type="integer",minimum=0,maximum=749),limit=page["limit"]),list(share))
        tools["sync_share_fork"]=a.tool("按共用几何另建方案",
            "用核对过的预览和同组冲突选择在目标基础上另建联用会话。不改两份原件，不传风量、摩擦系数或虚拟边界。实际项目需依据。",
            dict(share,decisions=decisions,new_session=name,preview_sha256=sha,reason=reason),
            [*share,"new_session","preview_sha256"],writes=True)
        tools["sync_preview"]=a.tool("预览改动","按当前版本在内存重建几何和可用的独立风量，列出联动井巷、体积分摊和失效读数。合并量使用内存断面。不写副本。返回 preview_sha256。",
            dict(pair,changes=edits,**page),["session","revision","changes"])
        tools["sync_batch"]=a.tool("提交已预览参数","按已核对的 preview_sha256 一次提交同组改动，生成一个新版本。实际项目必须提供变更依据。",
            dict(pair,changes=edits,preview_sha256=sha,reason=reason),["session","revision","changes","preview_sha256"],writes=True)
        tools["sync_compare"]=a.tool("按风路对比方案","逐段核对几何、体积分摊与风量。回读断面计算合并体积。默认对比上版和本版。可给 from_no、to_no。跨会话须同时给 other_session、other_revision。两个 revision 均为当前会话最新摘要。",
            dict(comparison,**page),["session","revision"])
        tools["sync_fork"]=a.tool("从历史另建方案","完整保留原会话。默认取当前版，也可用 from_no 选历史。带修改时提供当前版的 changes、preview_sha256。新方案重建工作文件，不复制旧存档风量。",
            dict(pair,new_session=name,from_no=version,reason=reason,changes=edits,preview_sha256=sha),
            ["session","revision","new_session"],writes=True)
        tools["sync_report"]=a.tool("导出方案对比表","按 sync_compare 参数和 comparison_sha256 复查两个版本，在工作台导出目录新建离线网页、CSV、JSON 和校验清单。",
            dict(comparison,comparison_sha256=sha),["session","revision","comparison_sha256"],writes=True)
        tools["sync_apply"]=a.tool("确认副本交接","sync 合并不冲突的改动。resolve 需要明确选择冲突来源。reset 归档改动并恢复副本。recover 处理上次中断。",
            dict(pair,mode=a.string("操作。",12,enum=["sync","resolve","reset","recover"]),ticket=sha,
                 choice=a.string("冲突采用哪一端。",12,enum=["3dmine","strings","ventsim","solidcraft"]),reason=reason),
                 ["session","revision","mode"],writes=True)
        tools["sync_restore"]=a.tool("取回历史版本","按版本号取回几何与参数并新建版本，保留历史。当前副本有待处理改动时停止。",
            dict(pair,revision_no=dict(type="integer",minimum=1),reason=reason),["session","revision","revision_no"],writes=True)
    if "hintcad" in groups:
        tools["hint_surface_build"]=a.tool("纬地项目转三维","核对同名 PM、3DR 等配套数据，生成开放道路曲面、3DMine、GLB、OBJ 和 DXF，不启动纬地。",
            dict(name=name,project=a.string("项目工作区内的 Prj、PM 或 3DR 相对路径。")),["name","project"],writes=True)
        tools["hint_surface_check"]=a.tool("核对道路模型","无名称时列出本机三维道路。指定名称时逐文件复核，包括地面未接合端。",dict(name=name,expected_sha256=sha))
    for key,spec in tools.items():
        a.need(key not in server.catalog,"工具名称重复。")
        server.catalog[key]=spec
        server.handlers[key]=(invoke,(server,a,key))
    return set(tools)

def _selected(data,number):
    """Read one model-space segment, with adjacent IDs grouped by endpoint."""
    rows=data["model"]["segments"]
    selected=[row for row in rows if row["airway_id"]==number]
    L.need(len(selected)==1,"指定版本中没有唯一对应的风路 ID。")
    row=selected[0]
    linked={}
    for side in ("start_node","end_node"):
        n=row[side]
        linked[n]=sorted({x["airway_id"] for x in rows if x["airway_id"]!=number
                          and n in (x["start_node"],x["end_node"])})
    out={k:v for k,v in data.items() if k not in ("model","history")}
    out.update(segment=row,connected=linked,flow_source=data["model"]["flow_source"],scope="published_revision",
               native_solver_verified=False,production_approval=False)
    if not data.get("historical"):out["history"]=data["history"][-1:]
    return out


def invoke(server,a,action,/,**kw):
    if action in ("cad_standards","cad_style_assess","cad_style_preview","cad_style_save_as"):
        import cad_ai
        try:
            return cad_ai.process(action,kw,allow_save=True)
        except cad_ai.RequestError as exc:
            raise a.Problem(str(exc)) from None
    try:
        if action in ("design_sections_preview","design_sections_save"):
            import section_inputs
            return section_inputs.process(server.work, kw, save=action==section_inputs.SAVE)
        if action in ("design_chain_preview","design_chain_build"):
            import report_chain
            return (report_chain.preview(server.work,**kw) if action==report_chain.PREVIEW
                    else report_chain.build(server.work,kw))
        if action=="hint_surface_build":return R.from_work(server.work,**kw)
        if action=="hint_surface_check":
            if "name" not in kw:
                a.need(not kw,"请指定要核对的道路名。")
                return dict(roads=R.catalog(server.work))
            return R.verify(server.work,**kw)
        engine=details(server)
        if action==OPEN:
            if "live_revision" in kw:
                a.need(set(kw)=={"session","revision","live_revision","airway_id"},
                       "即时联动请提供会话名、发布摘要、草稿摘要和风路编号。")
                number=kw["airway_id"]
                current=engine.live.request("live_state",dict(session=kw["session"],revision=kw["revision"],
                                            airway_id=number),tool=True)
                a.need(current["live_revision"]==kw["live_revision"],"草稿已变化，请先用 sync_live_state 重新核对。")
                return dict(ok=True,title=TITLE,version_no=current["no"],source_sha256=current["source_sha256"],
                            native_connect=False,seq=current["seq"],**kw)
            a.need("revision" not in kw,"只传发布摘要无法定位草稿。")
            if "follow_revision" in kw:
                a.need(set(kw) in ({"session","follow_revision"},{"session","follow_revision","airway_id"}),
                       "全矿跟随需要会话名和核对过的版本，可选实体井巷编号。")
                data=S.status(server.work,kw["session"],verify=True,inspect=False)
                a.need(data.get("example") in ("yunxiu_air","yunxiu_physical") and data.get("teaching") is True
                       and data["kind"]=="network","全矿跟随只适用于云岫实体和通风教学会话。")
                a.need(data["state"]=="clean" and not data["pending"] and data["revision"]==kw["follow_revision"],
                       "版本已更新或存在未处理的保存，请先核对当前版。")
                number=kw.pop("airway_id",88)
                a.need(type(number) is int and 1<=number<=238,"外部计算边界没有对应的实体井巷。")
                _selected(data,number)
                return dict(ok=True,title=TITLE,read_only=True,teaching=True,airway_id=number,
                            version_no=data["no"],source_sha256=data["source_sha256"],**kw)
            if "alignment" in kw:
                import sync_alignment as AL
                a.need(set(kw)=={"session","alignment"},"路线定位只接受会话和对应的 alignment。")
                AL.for_editor(server.work,**kw)
                return dict(ok=True,title=TITLE,read_only=True,**kw)
            number=kw.pop("airway_id",None)
            a.need(len(kw)<=1,"会话、报告项目、道路和内置案例只能指定一项。")
            a.need(number is None or "session" in kw or "example" in kw,"要定位井巷，请指定会话或内置案例。")
            if "project" in kw:
                _,status=L._source(server.work,kw["project"])
                return dict(ok=True,title=TITLE,project=kw["project"],baseline_sha256=status["baseline_sha256"])
            if "example" in kw:
                if kw["example"]=="linxi_air":
                    a.need(number is None or number<=17,"林溪通风练习仅有 V001 至 V017。")
                    return dict(ok=True,title=TITLE,example="linxi_air",read_only=True,teaching=True,
                                airway_id=number or 6,archive_only=True)
                a.need(kw["example"]=="yunxiu","不支持此案例。")
                a.need(number is None or number<=238,"云岫场景只含 V001 至 V238 实体轴线。")
                return dict(ok=True,title=TITLE,example="yunxiu",read_only=True,
                            **({"airway_id":number} if number is not None else {}))
            if kw:
                name=kw.get("session",kw.get("road"))
                if "session" in kw:available=[x['session'] for x in S.catalog(server.work)]
                else:available=[x['name'] for x in R.catalog(server.work)]
                a.need(name in available,"指定项目不可用。请先用 sync_status 查看目录。")
                if number is not None:
                    _selected(S.status(server.work,name,verify=True,inspect=False),number)
                    kw["airway_id"]=number
            return dict(ok=True,title=TITLE,**kw)
        if action==UI:
            return engine.request(kw["action"],app().decode(kw.get("body","{}")))
        if action.startswith("sync_live_"):
            return engine.live.request(action[5:],kw,tool=True)
        if action=="sync_route_lesson":
            import sync_route_lesson
            return sync_route_lesson.request(server.work, **kw)
        if action in ("sync_route","sync_route_preview"):
            import sync_alignment as AL
            return (AL.read if action=="sync_route" else AL.preview)(server.work,**kw)
        if action=="sync_quantities":
            import sync_quantities
            opts={k:kw.pop(k) for k in ("view","offset","limit","airway_id","node") if k in kw}
            return sync_quantities.page(engine.request("quantities",kw),**opts)
        if action=="sync_quantity_report":return engine.request("quantity_export",kw)
        if action=="sync_open_h":return S.open_h(server.work,**kw)
        if action=="sync_status":
            if "session" not in kw:
                a.need(not kw,"请指定会话后再检查。")
                return engine.home()
            number=kw.pop("airway_id",None)
            if number is not None:
                a.need(not kw.get("audit") and not kw.get("include"),"单段核对不能同时请求完整历史或全部模型。")
                data=S.status(server.work,kw["session"],revision_no=kw.get("revision_no"),verify=True)
                return _selected(data,number)
            if kw.get("audit"):
                a.need("revision_no" not in kw,"全历史核对不接受单个版本号。")
                return engine.request("audit",kw)
            if "revision_no" in kw:
                return S.status(server.work,kw["session"],revision_no=kw["revision_no"],verify=True)
            kw.setdefault("include",False)
            return engine.request("state",kw)
        if action=="sync_create":
            data=engine.request("new",kw)
            if "example" in kw:data.pop("model",None)
            return data
        if action=="sync_watch":return engine.request("watch",kw)
        if action=="sync_f5_prepare":return engine.request("f5_prepare",kw)
        if action=="sync_f5_check":
            start=kw.pop("offset",0)
            size=kw.pop("limit",15)
            data=engine.request("f5_check",kw)
            rows=data.get("flows",[])
            a.need(start<len(rows) or start==0,"起始位置超出存档核对范围。")
            data["row_count"]=len(rows)
            data["flows"]=rows[start:start+size]
            data["next_offset"]=start+size if start+size<len(rows) else None
            return data
        if action=="sync_air_template":return engine.request("air_template",kw)
        if action=="sync_air_preview":
            start=kw.pop("offset",0)
            size=kw.pop("limit",15)
            data=engine.request("air_preview",kw)
            key="segments" if "segments" in data else "terminals"
            rows=data[key]
            a.need(start<len(rows) or start==0,"起始位置超出预览范围。")
            if key=="segments":data.pop("terminals",None)
            data["row_count"]=len(rows)
            data[key]=rows[start:start+size]
            data["next_offset"]=start+size if start+size<len(rows) else None
            return data
        if action=="sync_share_preview":
            start=kw.pop("offset",0)
            size=kw.pop("limit",15)
            data=engine.request("share_preview",kw)
            rows=data["fields"]
            a.need(start<len(rows) or start==0,"起始位置超出共用几何的差异范围。")
            data["field_count"]=len(rows)
            data["fields"]=rows[start:start+size]
            data["next_offset"]=start+size if start+size<len(rows) else None
            report=data.pop("comparison")
            if report:
                data["summary"]=report["summary"]
                data["quantity_basis"]=report.get("quantity_basis")
            return data
        if action in ("sync_preview","sync_compare"):
            start=kw.pop("offset",0)
            size=kw.pop("limit",15)
            data=engine.request("plan" if action=="sync_preview" else "compare",kw)
            rows=data["changes"]
            a.need(start<len(rows) or start==0,"起始位置超出本轮差异范围。")
            data["changes"]=rows[start:start+size]
            data["next_offset"]=start+size if start+size<len(rows) else None
            data.pop("axes",None)
            return data
        if action=="sync_report":return engine.request("comparison_export",kw)
        if action=="sync_batch":kw["mode"]="edit"
        if action=="sync_edit":
            kw.update(mode="edit",changes=[{k:kw.pop(k) for k in ("airway_id","field","value")}])
        if action=="sync_restore":kw["mode"]="restore"
        if action=="sync_apply":
            a.need(("choice" in kw)==(kw["mode"]=="resolve"),"只有解决冲突时需要指定来源。")
            a.need(("ticket" in kw)==(kw["mode"]!="recover"),"请先核对工作副本和 ticket，中断恢复不需要票据。")
        verb={"sync_fork":"fork","sync_share_fork":"share_fork","sync_air_fork":"air_fork",
              "sync_f5_accept":"f5_accept"}.get(action,"apply")
        data=engine.request(verb,kw)
        data.pop("model",None)
        data['history']=data['history'][-1:]
        return data
    except a.Problem:raise
    except (Exception,SystemExit) as exc:
        if action.startswith("hint_surface"):
            message=str(exc)[:350] if isinstance(exc,(ValueError,L.LinkError)) else "道路转换未完成，请检查项目配套文件和目标名称。"
        else:message=app().public_error(exc)
        raise a.Problem(message) from exc

def resources(server,method,params):
    card=dict(uri=server.ui_uri,name=TITLE,mimeType=MIME,description="本地工作区的井巷联动与道路三维视图。")
    if method=="resources/list":return dict(resources=[card])
    if method=="resources/templates/list":return dict(resourceTemplates=[])
    if method=="resources/read" and params.get("uri")==server.ui_uri:
        return dict(contents=[dict(uri=server.ui_uri,mimeType=MIME,text=app().resource()[1],
            _meta={"ui":{"prefersBorder":False,"csp":{"connectDomains":[],"resourceDomains":[],"frameDomains":[]}},
                   "openai/widgetDescription":"选择矿山联用会话或道路项目，在当前面板内处理。"})])
    return None
