"""Reproducible, offline checks for teaching data. Never opens an engineering project or a CAD app."""
from __future__ import annotations

import math

from mine_link import need
import native_cab as cab
import native_geometry as geometry
import sync_model as model
import sync_scenarios as scenarios

# Road, haulage alignment and road-specific classroom items are outside this check.
EXCLUDED=frozenset(f"V{k:02d}" for k in (15,19,20,21,22,23,58,65,66,79))


def course():
    import practice
    codes=set(practice.index()["cards"])-EXCLUDED
    stats=practice.validate(codes=codes)
    need((stats['cards'],stats['questions'],stats['file_tasks'])==(118,261,85),"练习范围与本版清单不一致。")
    return "非道路练习", "118 道题的 261 项读数正反例和配套材料均相符，其中 85 题有文件核对规则。"


def readback():
    base=model.example()
    data,net,dxf=model._geometry(None,base,base["spec"])
    source=geometry._parse(model.tagged_dxf(dxf,"0123456789ABCDEF"))
    output=cab.unpack(geometry._render(source)[cab.PROJECT])
    delta=geometry._compare_geometry(source,geometry._read_strings(output[cab.STRINGS]),
                                     geometry._read_meshes(output[cab.MESHES]))
    need(len(data["segments"])==len(net["airways"])==len(source.meshes)==12 and len(source.strings)==47
         and delta<=1e-5,"原生几何往返数量或坐标偏差超限。")
    return "3DMine 格式回读", f"教学 DXF 转入 3DP 后回读 47 个点线对象和 12 个网体，最大坐标差 {delta:.6g} m。"


def alternate():
    base=model.example()
    a=scenarios._draft(None,base,base["spec"])
    changes=[dict(airway_id=11,field="length_m",value=29.)]+[
        dict(airway_id=i,field="k_kg_m3",value=.048) for i in (5,6)]
    b=scenarios._draft(None,base,scenarios._modified(base,a,changes))
    def ref(n):return dict(session="星岚",no=n,source_sha256=base["pin"])
    report=scenarios._pair((ref(1),a),(ref(2),b),"draft")
    old,new=({r["airway_id"]:r for r in q["segments"]} for q in (a,b))
    need(len(old)==len(new)==12 and len({s["body"] for s in new.values()})==12 and
         new[11]["body"]=="S0011" and new[11]["axis_layer"]=="AX_V11" and
         math.isclose(report["summary"]["length_m"]["delta"],3.) and
         math.isclose(report["summary"]["prism_m3"]["delta"],36.),"实体、图层、风路或长度体积不相符。")
    return ("井巷与总装映射","AX_V11 对应 V11 和 S0011。轴长由 26 m 增至 29 m，单段体积增加 36 m³。"),old,new,b


def network(old,new,after):
    for i,q in ((3,40/3),(5,20/3)):
        need(math.isclose(old[i]['independent_m3s'],10.) and math.isclose(new[i]['independent_m3s'],q),
             "支路风量与对照解不一致。")
    check=after["independent_check"]
    need(0<=check["max_flow_residual_m3s"]<1e-7 and 0<=check["max_passive_cycle_residual_pa"]<1e-7,
         "风量或回路压降残差超限。")
    return "风网独立试算","固定 20 m³/s，南支两段摩擦系数增至原值 4 倍。北、南支由各 10 变为 13.333 和 6.667 m³/s。"


def run():
    rows=[]
    def check(title,fn):
        try:
            item=fn()
            rows.append(dict(title=item[0],detail=item[1],passed=True))
        except (SystemExit,Exception) as err:
            # Never forward parser data, local path names or engineering inputs into diagnostics.
            rows.append(dict(title=title,detail="未通过，请检查安装包完整性和组件版本。",passed=False,
                             error=type(err).__name__))
    check("非道路练习",course)
    check("3DMine 格式回读",readback)
    assembly=None
    def scenario():
        nonlocal assembly
        assembly=alternate()
        return assembly[0]
    check("井巷与总装映射",scenario)
    if assembly is None:
        rows.append(dict(title="风网独立试算",detail="缺少已核对的教学风网，本项未运行。",passed=False))
    else:check("风网独立试算",lambda:network(*assembly[1:]))
    return dict(ok=all(r["passed"] for r in rows),rows=rows,teaching=True,
                native_solver_verified=False,production_approval=False,excluded=sorted(EXCLUDED),
                scope="仅使用内置教学数据。未启动原厂软件，未执行 F5、SC 实体重建或道路验证。")
