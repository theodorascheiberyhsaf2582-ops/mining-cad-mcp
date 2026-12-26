"""Project-aware routing across the existing native, exchange, road and ventilation adapters."""
from __future__ import annotations
import re
import mine_link as L
from mine_link import need

APPS={
    "3dmine":"3DMine Plus H",
    "solidcraft":"SolidCraft 0.72.0",
    "ventsim":"Ventsim DESIGN 6",
    "hintcad":"纬地 8.0 / AutoCAD 2014",
    "cad":"AutoCAD 2026",
    "gis":"GIS 与点云交换"
}


def route(info):
    """Select only the capabilities supported by this particular sealed project."""
    targets=set(info["targets"])
    stage=info["stage"]
    names=list(info["scenes"])
    count=len(info["segments"])
    ready=stage=="native_ready" and bool(info.get("native_sha256"))
    missing=[]
    options=[]
    if stage=="needs_inputs":missing.append("报告仍缺条件，先用 design_status 核对缺项，补资料后用 design_resume。")
    elif not ready:missing.append("尚无对应的原生工程。先用 native_prepare 完成本轮原生文件核对。")
    drift=ready and 0<count<=250 and "drifts" in names and {"ventsim","solidcraft"}<=targets
    scene="drifts" if drift else "design" if "design" in names else "overview"
    choices=["cad","gis"] if ready else []
    if ready:
        need({"cad","gis"}<=targets and scene in names,"本轮原生场景不完整，请核对项目。")
        options.append("独立出图默认 DXF，需要 DWG 时显式启用 dwg，使用 AutoCAD 2026。")
        if "hintcad" in targets:
            choices.append("hintcad")
            options.append("纬地交换使用 AutoCAD 2014 宿主。无起桩依据时仅标相对里程。")
        if "ventsim" in targets:
            choices.append("ventsim")
            options.append("风路需另给 vent_settings 才能核对初始 VSM。初值不能证明风流已解算。")
        if drift:choices.append("solidcraft")
        elif "solidcraft" in targets:
            missing.append("全段总装需要 1 到 250 段及 drifts 场景。可另用 link_build 选段导出。")
    return dict(ok=True,project=info["project"],stage=stage,teaching=info["teaching"],ready=ready,
          baseline_sha256=info["baseline_sha256"],native_sha256=info.get("native_sha256"),
          crs=info.get("crs"),z_datum=info.get("z_datum"),total_segments=count,
          scene=scene if ready else None,targets=choices,shared=drift,
          applications=[APPS[k] for k in (["3dmine"] if ready else [])+choices],
          missing=missing,options=options,production_approval=False,
          next_tool="suite_build" if ready else "design_status" if stage=="needs_inputs" else "native_prepare",
          note="只规划本轮已有专题。厂商组件与许可另查。每次生成独立批次，不启动桌面或代做 F5、JD 导入。")


def plan(work,project):
    return route(L.status(work,project))


def build(work,project,batch,expected_sha256,native_sha256,*,dwg=False,vent_settings=None,start_station_m=None,vent_sha256=None):
    need(all(isinstance(x,str) and re.fullmatch(L.HASH,x) for x in (expected_sha256,native_sha256)),
         "请先用 suite_plan 取得本项目报告和原生文件的两项摘要。")
    info=plan(work,project)
    need(info["ready"] and L.match(info["baseline_sha256"],expected_sha256) and
         L.match(info["native_sha256"],native_sha256),"项目待补资料或来源已变化，请重查 suite_plan。")
    targets=info["targets"]
    need(start_station_m is None or "hintcad" in targets,"本轮没有道路专题，不能指定起桩。")
    need(vent_settings is None or ("ventsim" in targets and bool(vent_settings)),
         "风阻依据仅用于有井巷专题的项目。")
    receipt=L.build(work,project,batch,targets,scene=info["scene"],expected_sha256=expected_sha256,
         native_sha256=native_sha256,all_segments=info["shared"],shared=info["shared"],dwg=dwg,
         vent_settings=vent_settings,vent_sha256=vent_sha256,start_station_m=0. if start_station_m is None else start_station_m,
         suite_info={"scope":info["applications"],"missing":info["missing"],"scene":info["scene"],
                     "relative_station":"hintcad" in targets and start_station_m is None})
    verified=L.verify(work,batch,expected_sha256=receipt["sha256"])
    need(verified["ok"] and verified["pinned"],"套件已生成目录，最终复核未通过。请保留原目录重新检查。")
    receipt.update(scene=info["scene"],pinned=True,production_approval=False,native_solver_verified=False,
                   scope=info["applications"],relative_station="hintcad" in targets and start_station_m is None)
    return receipt
