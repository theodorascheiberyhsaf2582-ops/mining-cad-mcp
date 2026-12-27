"""Separate tool catalogs sharing a local, bounded stdio transport and a common project directory."""
from pathlib import Path
import re
import math

import mine_link as L
import native_exchange as exchange

GUIDE={
    "mine3d":"跨软件整套成果先用 suite_plan 再用 suite_build。地质报告用 design_run，缺资料用 design_resume。native_inspect 查层，native_view 出视图。实机明确启用 open_in_3dmine。"
             "3DMine、Ventsim 和 SolidCraft 共用分段先查 link_status，再 link_shared 与 link_segments。独立 CAD 2026、三维 GIS、井巷、风路、纬地交换先查 link_status 再 link_build，分清生成、实机操作和核验。",
    "ventsim":"仅操作 Ventsim DESIGN 教学和模拟文件，不连接真实设备。先用 vent_status 区分组件、模板和求解状态。"
              "F5 先 vent_f5_prepare 获取零初值副本，实机核对模式和收敛后另存，vent_f5_check 查回件。"
              "查看器不能重算。独立解算、厂商脚本和实机结果分别核对，不补造边界。",
    "hintcad":"纬地按 AutoCAD 2014 配置。先查 hint_status，再查格式、读示例或从已完成的露天道路导出交换文件。"
              "原生导入用 hint_native_prepare 建副本，实机 JDZB_IN 后用 hint_native_check 对照另存 JD。"
              "文件工具不启动宿主、不执行外部脚本。CAD 独立 DWG 出图交给 mine3d 的 link_build 使用 2026。"
}
def schemas(a,key):
    S,T,B=a.string,a.tool,a.flag
    def one(desc,values):
        return S(desc,80,enum=list(values))
    sha=S("在本批次之外保留的 SHA-256 摘要。",64,pattern=r"^[A-Fa-f0-9]{64}$")
    batch=S("联合建模目录下的新批次名，不含路径。",80,pattern=a.NAME["pattern"])
    review=dict(batch=S("此前生成的联动批次名。",80,pattern=a.NAME["pattern"]),expected_sha256=sha)
    if key in exchange.STOPS:
        receipt=dict(run_id=S("准备步骤返回的本轮编号。",28,pattern=exchange.RUN),
                     task_sha256=S("独立保存的复测任务 SHA-256，区别于批次摘要。",64,pattern=r"^[A-Fa-f0-9]{64}$"),
                     observation=one("本次实机观察，仅作限制或记录，默认 unknown，不能单独证明成功。",
                                     ("unknown","reopened",*exchange.STOPS[key])))
    build=dict(project=a.NAME,batch=batch,expected_sha256=S("报告移交基线的 SHA-256。",64,pattern=r"^[A-Fa-f0-9]{64}$"))
    offset=dict(type="integer",minimum=0,maximum=1000000,description="略过的条数，默认 0。")
    paging=dict(offset=offset,limit=a.LIMIT)
    start=dict(type="number",minimum=0,maximum=1e9,description="平面里程起桩，单位米，最多三位小数，无断链。")
    vent=S("已核实风路条件的工作区相对 JSON 文件。包括来源 source、k_kg_m3 与明确的 section_policy。")
    checktext="核对指定批次内所有文件及原项目基线。expected_sha256 为此前保存在包外的联动清单摘要。"
    if key=="mine3d":
        return {
          "suite_plan":T("规划矿山设计交付","只读检查报告、原生项目和专题。列出本轮能交付的内容、软件分工、缺项与选项。",
                         dict(project=a.NAME),["project"]),
          "suite_build":T("按项目生成整套矿山成果","按 suite_plan 的同一报告与原生摘要生成独立批次，复核后返回入口。"
                         "井巷选全段、风路、参数总装和场景，露天运输选纬地交换。默认 DXF 与 GIS，明确选择 dwg 才调用 2026 控制台。",
                         dict(**build,native_sha256=sha,dwg=B("开关 AutoCAD 2026 后台 DWG 导出。"),
                              vent_settings=vent,start_station_m=start),
                         ["project","batch","expected_sha256","native_sha256"],writes=True),
          "link_environment":T("查联合建模组件","核对 SolidCraft CLI、Ventsim DESIGN、纬地 2014 组件及 AutoCAD 2026 控制台，不启动应用。",{}),
          "link_status":T("查可联动成果","只读复查设计和原生目录。返回可用专题、原生场景和井巷路线段号。翻页看其余段号。",
                          dict(project=a.NAME,**paging),["project"]),
          "link_build":T("新建联合建模批次","从已复核的报告项目向一个或多个目标生成独立交付件。"
                     "cad 默认 DXF，明确要求 DWG 时启用 dwg。solidcraft 须选路线或明确全段。"
                     "ventsim 无参数时只出几何与缺项。hintcad 要有道路专题。自定义视图仅约束 CAD 与 GIS。",
                     dict(**build,targets=dict(type="array",items=one("目标",L.TARGET_NAMES),minItems=1,maxItems=5,uniqueItems=True,
                            description="cad、gis、ventsim、solidcraft、hintcad 中选取。"),
                          scene=S("CAD 与 GIS 原生场景，默认 overview，基准全图为 design。",64),
                          run_id=S("用 native_view 生成的原始筛选范围，须同项目、同场景。",32,pattern=r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{12}$"),
                          native_sha256=sha,route=S("井巷路线原编号。",80),
                          segment=dict(type="integer",minimum=1,maximum=50000,description="段号从 1 开始。"),
                          all_segments=B("明确要求时按原段建多个独立 SolidCraft 模型。"),
                          dwg=B("调用已核对的 AutoCAD 2026 后台控制台另存 DWG 并重开回导。"),
                          vent_settings=vent,start_station_m=start),["project","batch","targets"],writes=True),
          "link_shared":T("同一井巷联用三个软件","按原分段生成 3DMine 工程、Ventsim 风路、SolidCraft 可编辑总装和逐段对照页。"
                   "报告项目给 project、expected_sha256（基线）、native_sha256，可传 vent_settings。"
                   "独立矩形风网用 source_batch、expected_sha256（原批次）和 placement，可配对提供 F5 的 run_id 与 task_sha256。"
                   "不会启动桌面或推定解算通过。最多 250 段。",
                   dict(**build,native_sha256=sha,vent_settings=vent,source_batch=review["batch"],
                        placement=S("米制 ENZ 定位依据 JSON，工作区相对路径。"),
                        run_id=S("原生任务号，仅用于所选风网的 F5 回件。",28,pattern=exchange.RUN),
                        task_sha256=sha),["batch","expected_sha256"],writes=True),
          "link_segments":T("查联用分段","按路线、段号、风路号或实体号定位，返回原生层、对照坐标、断面与分开的风量来源。",
                   dict(**review,**paging,route=S("原路线名。",80),segment=dict(type="integer",minimum=1,maximum=50000),
                        airway_id=dict(type="integer",minimum=1,maximum=2147483647),
                        body=S("总装体编号。",5,pattern=r"^S[0-9]{4}$")),["batch","expected_sha256"]),
          "link_solid_check":T("核对总装回件","读取本批 mine.sc 另存副本的毫米轴长，逐段列出新旧终点、风路号与共用节点冲突。只读参数，不执行回件。",dict(**review,
                   model=S("工作区内原批次外的 SC 总装副本相对路径。")),["batch","expected_sha256","model"]),
          "link_solid_build":T("按核对过的长度另建三软件复核稿","仅原报告联用批次的单直段自由末端。需先 link_solid_check，给原批次摘要、回件摘要和调整依据。保留原始设计，不继承风量。",
                   dict(batch=batch,previous=review["batch"],expected_sha256=sha,model=S("已核对的 SC 副本相对路径。"),
                        model_sha256=sha,basis=S("调整依据及用途。",512)),
                   ["batch","previous","expected_sha256","model","model_sha256","basis"],writes=True),
          "link_verify":T("复查联合建模批次",checktext,review,["batch"])}
    if key=="hintcad":
        fmt=one("原厂道路示例的文件类别。JDW 适用于示例 2。",("prj","jdw","jd","pm","sta","dmx","zdm","hdm","wid","sup","lj","tf","ctr","3dr"))
        sample=one("安装示例 1、2 或 15t。",("1","2","15t"))
        return {
          "hint_status":T("查纬地组件","核对 AutoCAD 2014 和本机纬地 8.0.8.2 指纹及支持的文件类型。",{}),
          "hint_example":T("读纬地示例","只读安装目录的指定原厂文件，分页返回，默认读示例 1 的 PRJ。",dict(sample=sample,format=fmt,**paging)),
          "hint_inspect":T("查纬地文本文件","读取工作区内单个纬地文本文件。PRJ 引用只列清单，不跟随外部路径。",
                          dict(file=S("纬地文件相对路径。"),**paging),["file"]),
          "hint_from_mine":T("导出矿山道路","从本轮道路专题生成纬地交换件、桩号和放样坐标。无曲线设计依据时仅作控制折线。"
                       "不会打开 AutoCAD。",dict(**build,start_station_m=start),["project","batch"],writes=True),
          "hint_verify":T("复核纬地批次",checktext,review,["batch"]),
          "hint_native_prepare":T("准备纬地实机导入","核对独立保存的批次摘要，在原批次之外另建工作副本。"
                     "返回 AutoCAD 2014 的 JDZB_IN 操作说明、交点检查值、另存位置和复测任务摘要。不会启动 CAD。",
                     review,["batch","expected_sha256"],writes=True),
          "hint_native_check":T("查原生 JD 回件","重验任务和原始批次，读取同轮 imported.jd，逐点核对 JDW 与 JD。"
                     "遇到未检测到软件锁请标记 lock_missing。此工具不能证明实机操作。",
                     receipt,["run_id","task_sha256"]),
          "hint_compare":T("对照纬地回件","复查联动批次后对照独立回件。支持 JDW 对 JD 及同格式的文本回件。"
                    "不执行文件指向的其他程序。",dict(**review,returned=S("单独回件的工作区相对路径。")),["batch","returned"])}
    model=S("工作区内点名的本地 .vsm 相对路径。")
    spec=S("含 name、nodes 和 airways 的工作区相对 JSON。")
    airway=dict(type="integer",minimum=1,maximum=2147483647,description="精确指定风路 Unique No，非表格序号。")
    return {
      "vent_status":T("检查 Ventsim DESIGN","检查程序和教学模板指纹，不启动程序。不连接真实设备。",{}),
      "vent_f5_prepare":T("准备 F5 复测","只提取本轮已核对的零风量初值和明确边界的闭合模拟风网。"
                     "另建工作副本，返回操作说明、目标路径及任务摘要。不会向桌面发送按键。",
                     review,["batch","expected_sha256"],writes=True),
      "vent_f5_check":T("查 F5 另存回件","重验原批次和副本，核对同轮 F5.vsm 的风路标识、边界、变化值、守恒及压差。如有 Reopen.vsm 一并核对。"
                     "查看器填 viewer，已算但不能另存填 save_unavailable，地表未明填 elevation_review。文件不证明按键或收敛。",
                     receipt,["run_id","task_sha256"]),
      "vent_example":T("查看原厂示例风路","按 Unique No 或页码只读已核对的本机 DemoMine.vsm。",dict(airway=airway,**paging)),
      "vent_inspect":T("读已保存风路","读取风路坐标、断面、风量和压力等已存字段，绝不把保存值认作新计算。",dict(model=model,airway=airway,**paging),["model"]),
      "vent_report":T("导出已存风量","将指定模型的已保存风路值导出为独立 CSV，未启动求解。",dict(model=model,batch=batch),["model","batch"],writes=True),
      "vent_build":T("从风网建初始模型","从有明确节点、断面和摩擦依据的矩形模拟风网新建 VSM 和 DXF。无模板保留结构化风网。",dict(spec=spec,batch=batch),["spec","batch"],writes=True),
      "vent_demo":T("运行闭环教学案例","虚拟六节点七风路，地表 100 米，总风量 20 m³/s。建立零初值和独立回放，不触发 F5。",
                    dict(batch=batch, variant=one("equal 等阻（默认）或 south_x4 南支两段摩擦系数乘四。",("equal","south_x4"))),
                    ["batch"],writes=True),
      "vent_solve":T("独立试算模拟风网","闭合矩形、定风量边界、等温稳态、无局阻的独立试算。不能代替实际矿井通风设计或厂商重算。",dict(spec=spec,batch=batch),["spec","batch"],writes=True),
      "vent_check":T("按风路号核对回件","核对 Unique No、方向、长度、断面和摩擦条件。启用 flows 时还核对指定风量、节点连续性和无动力回路压差。",
                    dict(spec=spec,model=model,initial=S("可选，同源零风量初始 VSM 相对路径。需 flows=true。按 GUID 核对无源反向另存并还原符号。"),
                         flows=B("仅限有明确边界的闭合矩形试算。")),["spec","model"]),
      "vent_from_mine":T("井巷转初始风网","从 3DMine 井巷读取节点、断面和路线。缺少参数时保留真实几何和问题清单，不指定风量。"
                     "非矩形采用哪种近似须在 settings 内明确给出。",dict(**build,settings=vent),["project","batch"],writes=True),
      "vent_reconcile":T("按路线取回已有结果","复查井巷来源批次和所交 VSM 同号、方向、断面、系数后生成带路线、段号、风量和节点平衡的独立对照表。",
                    dict(previous=S("vent_from_mine 或 link_build 的批次名。",80),expected_sha256=sha,model=model,batch=batch),["previous","model","batch"],writes=True),
      "vent_verify":T("复核风网批次",checktext,review,["batch"]),
      "vent_static":T("请求厂商静态情景","仅在用户明确要求原厂模拟，模型已在 Ventsim DESIGN 配置静态脚本、具备相应许可且数据已核实时使用。"
                      "复制输入，在独立桌面调用已匹配的程序。结果仍需检查工况和收敛。",dict(model=model,model_sha256=sha,
                      scenario=S("已配置的工况 CSV，首列 Script、Unique No，其他限 Width、Height、kFactor、QuantityFix。"),
                      scenario_sha256=sha,batch=batch),["model","scenario","batch","model_sha256","scenario_sha256"],writes=True)}


def configure(server,a,key):
    if key not in GUIDE:raise ValueError("未知连接。")
    added=schemas(a,key)
    server.catalog.update(added)
    for name in added:
        server.handlers[name]=(invoke,(a,name,server.work))
    return GUIDE[key]+(f" 练习目录 {server.home}，提交件相对本轮「提交」。" if key=="mine3d" else ""),set(added)

def _hint():
    L.mod("hint_road")
    import hint_host
    L.need(Path(hint_host.__file__).resolve()==L.BASE/"hintcad-control/scripts/hint_host.py","未确认纬地读取模块。")
    return hint_host

def _environment():
    import h_session
    so=L.mod("drift_solid")
    exe,why=so._engine(None)
    return dict(mine=h_session.status(),autocad=L.mod("mine_cad").status(),hintcad=_hint().status(),
                ventsim=L.mod("vent_bridge").status(),solidcraft=dict(matched=exe is not None,
                version="0.72.0" if exe else None,reason=why),gis=dict(GeoPackage="1.3",XYZ=True,app_opened=False),
                note="只读本机版本与交换能力，不判断授权、活动图面或计算状态。")

def _hint_compare(a,work,batch,returned,expected_sha256=None):
    mod=L.mod("hint_road")
    root,meta,digest=L._verified(work,batch,expected_sha256,kind="hintcad")
    path=a.document(work,returned,(".jdw",".jd",".sta",".dmx",".zdm",".hdm"))
    a.need(not path.is_relative_to(root),"请提供原交付目录之外的回件。")
    if path.suffix.lower()==".jd":
        result=L.mod("hint_return").compare(a.regular(root/"hintcad/road.jdw"),path)
        a.need(result["source_sha256"]==meta["files"]["hintcad/road.jdw"]["sha256"]
               and L.sha(path)==result["return_sha256"] and L.sha(root/L.MANIFEST)==digest,"对照期间文件变化。")
        return dict(**result,baseline_sha256=digest)
    source=a.regular(root/"hintcad"/("road"+path.suffix.lower()))
    a.need(L.sha(source)==meta["files"][source.relative_to(root).as_posix()]["sha256"],"原件已发生变化。")
    p=mod.inspect_file(source,offset=0,limit=100);q=mod.inspect_file(path,offset=0,limit=100)
    digest2=q["sha256"];cursor=0;changed=None
    a.need(max(p["total"],q["total"])<=5000,"回件过长，请按路线分段核对。")
    while True:
        for i,(x,y) in enumerate(zip(p["rows"],q["rows"])):
            if x!=y:
                changed=cursor+i+1;break
        if changed or not p["rows"] or not q["rows"]:break
        if p["next_offset"] is None or q["next_offset"] is None:break
        cursor+=100
        p=mod.inspect_file(source,offset=cursor,limit=100);q=mod.inspect_file(path,offset=cursor,limit=100)
        a.need(q["sha256"]==digest2,"核对期间回件发生了变化。")
    if not changed and p["total"]!=q["total"]:changed=1+min(p["total"],q["total"])
    a.need(L.sha(path)==digest2 and p["sha256"]==L.sha(source),"对照期间文件发生了变化。")
    return dict(ok=changed is None and p["header"]==q["header"],baseline_sha256=digest,return_sha256=digest2,
                total=p["total"],returned=q["total"],first_different_record=changed,
                header_matches=p["header"]==q["header"],same_bytes=digest2==p["sha256"],
                native_verified=False,note="对照头部和逐行解析值。相符不能证明曾在纬地导入、重算或另存。")

def _hint_run(a,work,name,**kw):
    mod=L.mod("hint_road")
    if name=="hint_status":return _hint().status()
    if name=="hint_native_prepare":return exchange.prepare(work,"hintcad",**kw)
    if name=="hint_native_check":return exchange.check(work,"hintcad",**kw)
    if name=="hint_from_mine":return L.build(work,targets=["hintcad"],**kw)
    if name=="hint_verify":return L.verify(work,kind="hintcad",**kw)
    if name=="hint_compare":return _hint_compare(a,work,**kw)
    if name=="hint_example":
        file=_hint().example(kw.pop("sample","1"),kw.pop("format","prj"))
    else:
        file=a.document(work,kw.pop("file"),tuple("."+s for s in mod.EXTENSIONS))
    return mod.inspect_file(file,**kw)

def _vent_run(a,work,name,**kw):
    v=L.mod("vent_bridge")
    if name=="vent_status":return v.status()
    if name=="vent_f5_prepare":return exchange.prepare(work,"ventsim",**kw)
    if name=="vent_f5_check":return exchange.check(work,"ventsim",**kw)
    if name=="vent_verify":return L.verify(work,kind="ventsim",**kw)
    if name=="vent_from_mine":return L.build(work,targets=["ventsim"],vent_settings=kw.pop("settings",None),**kw)
    if name=="vent_example":return v.inspect(v.template(),**kw)
    model=a.regular(a.document(work,kw.pop("model"),(".vsm",)),64*1024**2) if "model" in kw else None
    if name=="vent_inspect":return v.inspect(model,**kw)
    specfile=(a.document(work,kw.pop("spec"),(".json",)) if "spec" in kw else
              v.SCRIPT.parent/"assets/loop.json" if name=="vent_demo" else None)
    copies=[f for f in (model,specfile) if f]
    scenario=None
    if name=="vent_static":
        scenario=a.regular(a.document(work,kw.pop("scenario"),(".csv",)),2*1024**2)
        copies.append(scenario)
    before={str(i):L.sha(p) for i,p in enumerate(copies)}
    spec=L.data(specfile,16*1024**2) if specfile else None
    if name=="vent_demo":
        variant=kw.pop("variant","equal")
        a.need(variant in ("equal","south_x4") and len(spec["nodes"])==6 and len(spec["airways"])==7
               and all(n["z"]==100 for n in spec["nodes"]),"教学模型与既定场景不符。")
        spec["surface_elevation_m"]=100
        if variant=="south_x4":
            spec["name"]="Loop split test - South x4"
            for edge in spec["airways"]:
                if edge["id"] in (4,5):
                    edge["k"]*=4
    if name=="vent_check":
        if "initial" not in kw:return v.check(spec,model,**kw)
        a.need(kw.get("flows") is True,"按同源初值对照另存件必须指定 flows=true。")
        initial=a.regular(a.document(work,kw["initial"],(".vsm",)),64*1024**2)
        a.need(model!=initial,"请分别指定零初值和另存回件。")
        pin=L.sha(initial)
        result=v.f5_compare(spec,initial,model)
        a.need(L.sha(initial)==pin==result["source_sha256"] and
               L.sha(model)==before["0"]==result["return_sha256"] and L.sha(specfile)==before["1"],
               "初值、回件或工况文件在核对期间变化。")
        return result
    batch=kw.pop("batch")
    def make(dest):
        out=dest/"ventsim"
        more={};warnings=[]
        if name in ("vent_build","vent_solve","vent_demo"):
            answer=v.create(spec,out,solve=(name!="vent_build"))
            if name=="vent_demo":
                more["teaching"]=True
                answer["teaching_variant"]=variant
            if spec.get("surface_elevation_m") is None:
                warnings.append("尚未提供地表标高。模板中的环境参数仅供占位。实机计算前应按矿区基准核实。")
            if not answer["initial_verified"]:warnings.append(answer["action"])
        elif name=="vent_report":
            answer=v.report(model,out)
            answer["status"]="saved_state"
        elif name=="vent_reconcile":
            prev=kw["previous"]
            root,meta,sha=L._verified(work,prev,kw.get("expected_sha256"),kind="ventsim")
            mapping=root/"ventsim/drift_map.json"
            a.need(mapping.is_file() and "ventsim/drift_map.json" in meta["files"],"需要原井巷转风网批次。")
            a.need(not model.is_relative_to(root),"请选用原批次以外的已存风网副本。")
            map_hash=meta["files"]["ventsim/drift_map.json"]["sha256"]
            a.need(L.sha(mapping)==map_hash,"井巷与风路对照关系已改变。")
            answer=v.reconcile(L.data(mapping),model,out)
            a.need(L.sha(mapping)==map_hash and L.sha(root/L.MANIFEST)==sha,"核对时井巷或风路来源发生变化。")
            more.update(previous=prev,previous_sha256=sha)
            more.update({k:meta.get(k) for k in ("project","baseline_sha256","native_sha256","teaching","crs","z_datum")})
        elif name=="vent_static":
            answer=v.static_run(model,scenario,out,kw["model_sha256"],kw["scenario_sha256"])
            warnings.append("核对厂商输出中的工况、单位及收敛信息。控制台返回不能独立证明求解成功。")
            if not answer["output_returned"]:warnings.append("未取得经确认的原厂输出，不能引用本次运行的数值。")
        else:raise a.Problem("不支持该模型操作。")
        a.need(before=={str(i):L.sha(p) for i,p in enumerate(copies)},"源文件已变化，请另行核对。")
        return dict(results={"ventsim":answer},operation=name,source_hashes=before,warnings=warnings,
                    status="review" if warnings else "complete",**more)
    return L._publish(work,batch,make)

def invoke(a,name,work,**kwargs):
    try:
        work=L.folder(work)
        if name=="suite_plan":result=L.mod("mining_suite").plan(work,**kwargs)
        elif name=="suite_build":result=L.mod("mining_suite").build(work,**kwargs)
        elif name=="link_environment":
            result=_environment()
        elif name=="link_status":
            d=L.status(work,kwargs["project"])
            offset=kwargs.get("offset",0);limit=kwargs.get("limit",10)
            d["total_segments"]=len(d["segments"])
            d["segments"]=d["segments"][offset:offset+limit]
            d["next_offset"]=offset+limit if offset+limit<d["total_segments"] else None
            result=d
        elif name=="link_build":result=L.build(work,**kwargs)
        elif name in ("link_shared","link_segments"):
            import shared_model
            result=(shared_model.build if name=="link_shared" else shared_model.inspect)(work,**kwargs)
        elif name in ("link_solid_check","link_solid_build"):
            import solid_return
            result=(solid_return.check if name=="link_solid_check" else solid_return.build)(work,**kwargs)
        elif name=="link_verify":result=L.verify(work,**kwargs)
        elif name.startswith("hint_"):result=_hint_run(a,work,name,**kwargs)
        elif name.startswith("vent_"):result=_vent_run(a,work,name,**kwargs)
        else:raise a.Problem("未知操作。")
        a.need(len(a.dump(result).encode("utf8"))<=768*1024,"结果过长，请减少每页条数或按单个专题复查。")
        return result
    except a.Problem:
        raise
    except L.LinkError as exc:
        raise a.Problem(str(exc)) from exc
    except ValueError as exc:
        if type(exc).__name__=="VError":raise a.Problem(str(exc)) from exc
        if name.startswith("hint_"):
            msg="请检查纬地文件类型、列数、桩号、断链、起桩精度及同级资料摘要。"
        elif name.startswith("vent_"):
            msg="请检查 VSM 格式、网络连通性、数值、风路摩擦条件、断面策略和已核实的边界。"
        else:
            msg="请检查场景名、运行编号、输入来源、专题文件与独立摘要。"
        raise a.Problem(msg) from exc
    except (ImportError,FileNotFoundError) as exc:
        raise a.Problem("没有找到对应的文件或模块，请核对本机安装、所选示例及资料位置。") from exc
