"""Read whitelisted geometric deltas from stable snapshots. Never launch returned projects."""
from __future__ import annotations
from collections import defaultdict
import math
from pathlib import Path
import uuid
import zlib

import mine_link as L
from mine_link import need
import native_geometry as ng
import native_return
import sync_model as M
import solid_return


def _update(changes,key,new):
    need(key not in changes or M.same(changes[key],new), M.describe(key)+" 在同一文件中出现互相矛盾的值。")
    changes[key]=new


def _mine_other(ref,strings,meshes,axes):
    """Accept auxiliary geometry only if it matches the base or the recomputed proposal."""
    actual=[s for s in strings if s.layer not in axes]
    model=ng.Model([s for s in ref.strings if s.layer not in axes],ref.meshes if meshes is not None else [],{},[])
    ng._compare_geometry(model,actual,meshes or [],by_layer=True)


def _from_h(point,old):
    # H writes strings at five decimal places. Keep all unchanged components at source precision.
    return [b if abs(a-b)<=5.001e-6 else a for a,b in zip(point,old)]


def _markers(reference,actual,tag,coords,changes):
    """H editp can pick a point marker ahead of an overlapping axis or section corner."""
    layer="UG_NODES_MC_"+tag
    before=[s.vertices for s in reference.strings if s.layer==layer]
    need(before and len(actual)==len(before) and all(len(v)==1 for v in before+actual),
         "原生节点标记的数量、层名或结构已变化。")
    moved=[(a[0],b[0]) for a,b in zip(before,actual) if not M.same(a[0],_from_h(b[0],a[0]))]
    if not moved:return {}
    need(len(before)==len(coords),"原生标记与风网节点不能一一对应，请编辑已映射的轴线。")
    def find(point):
        return [key for key,xyz in coords.items() if M.same(xyz,_from_h(point,xyz))]
    identities=[find(a[0]) for a in before]
    need(all(len(xs)==1 for xs in identities) and len({xs[0] for xs in identities})==len(coords),
         "原始节点标记不唯一，无法确定对应的风路。")
    result={}
    for src,dst in moved:
        node=find(src)[0]
        key="node:"+node
        new=_from_h(dst,coords[node])
        need(not find(dst),"节点标记发生重排或移动到既有节点，应先核对连接关系。")
        if key in changes:
            need(M.same(new,changes[key]),M.describe(key)+" 同时收到不同的标记和轴线坐标。")
        else:
            # Without a tag on each individual point more than one unmatched move is ambiguous.
            need(len(moved)==1,"一次只移动一个独立标记。多点移动请同时更新对应的轴线。")
            changes[key]=new
            result[node]=dict(before=coords[node],after=new)
    return result


def _mine(seed,base,prior,doc,path,*,marker_moves=None):
    with_mesh=path.suffix.lower()=='.3dp'
    if with_mesh:
        strings,meshes,*_=native_return._decode(path.read_bytes())
    else:strings,meshes=ng._read_strings(path.read_bytes()),None
    tag=doc.get("generation")
    need(tag and any(s.layer=="UG_NODES_MC_"+tag for s in strings),
         "本次保存来自旧版或另一会话，或缺少节点层标记。请重新载入当前副本后再改。")
    axes=defaultdict(list)
    for s in strings:axes[s.layer].append(s.vertices)
    groups=defaultdict(list)
    for row in doc['segments']:groups[row['axis_layer']].append(row)
    coords=M.xyz(doc["spec"])
    seen={}
    for key,parts in groups.items():
        need(len(axes[key])==1 and len(axes[key][0])==len(parts)+1,"3DMine 轴层、顶点数或分段关系已变动。")
        pts=axes[key][0]
        for row in parts:
            j=row['segment']
            for idx,node in [(j-1,row['start_node']),(j,row['end_node'])]:
                old=coords[node]
                point=_from_h(pts[idx],old)
                _update(seen,'node:'+node,point)
    changes={k:pt for k,pt in seen.items() if not M.same(pt,coords[k[5:]])}
    reference=ng._parse((prior/'shared/source.dxf').read_bytes())
    marker="UG_NODES_MC_"+tag
    inferred=_markers(reference,axes[marker],tag,coords,changes)
    candidate=M.patch(base,doc['spec'],changes)
    checked_layers=set(groups)|{marker}
    try:_mine_other(reference,strings,meshes,checked_layers)
    except ValueError:
        need(changes,"3DMine 存在轴线以外的改动，不能用旧断面或旧实体覆盖。")
        _,_,dxf=M._geometry(seed,base,candidate)
        try:_mine_other(ng._parse(M.tagged_dxf(dxf,tag)),strings,meshes,checked_layers)
        except ValueError as exc:
            raise L.LinkError("图层、断面、网格或附加对象不匹配。可能保存了旧窗口，请保留副本后重新核对。") from exc
    if marker_moves is not None:marker_moves.update(inferred)
    return changes,False


def _sc(seed,base,prior,doc,path):
    rows={r['body']:r for r in doc['segments']}
    previous=(prior/M.EXPORT["solidcraft"]).read_bytes()
    blob=path.read_bytes()
    tag=doc.get("generation")
    need(tag and any(f.get("name")=="Prism_S0001_MC_"+tag for f in solid_return._read(blob)["features"] if isinstance(f,dict)),
         "总装来自旧版或另一会话，或版本特征已改变。请重新载入当前 SC 再修改。")
    change=solid_return.changes(doc,previous,blob)
    values={}
    for edit in change['changes']:
        row=rows[edit['body']]
        for k,x in M.length_patch(row,edit['after_m']).items():_update(values,k,x)
    M.patch(base,doc['spec'],values)
    return values,False


def _native_rounded(actual,source):
    """Recognize save-time millimetre rounding only, not a general movement tolerance."""
    if abs(actual-source)<=5e-6:return True
    # Single precision storage can move the rounded coordinate by part of one ULP.
    # An integral mm source must still retain the same mm in the returned file.
    return (round(actual,3)==round(source,3) and abs(actual-source)<=.00056 and
            abs(actual-round(source,3))<=min(.00006,max(2e-5,abs(source)*6e-8)))


def _saved_axes(vent,original,prior,path,records,rows,info):
    # A real F5 Save As may swap passive endpoints and quantize coordinates.
    # Only accept that interpretation for a checked result against the sealed initial VSM.
    flip=False
    rounded=False
    pts=M.xyz(original)
    for r in records:
        i=int(r["Unique No"])
        need(i in rows,"VSM 编号与工作副本不同。")
        seg=rows[i]
        pair=seg["start_node"],seg["end_node"]
        ends=r["Entry Node"],r["Exit Node"]
        if ends==pair[::-1]:flip=True
        elif ends!=pair:raise L.LinkError("VSM 节点编号发生变化。")
        for j,name in enumerate(ends,1):
            for c,a in zip("XYZ",pts[name]):
                b=float(r[c+str(j)])
                if abs(b-a)>5e-6 and _native_rounded(b,a):rounded=True
    if not flip and not (rounded and any(abs(float(r["Quantity"]))>1e-9 for r in records)):
        return records,False
    # Keep normal, same-direction edits on the existing editable path.
    simple=all(_native_rounded(float(r[c+str(j)]),a) for r in records
               for j,name in enumerate((r["Entry Node"],r["Exit Node"]),1) for c,a in zip("XYZ",pts[name]))
    if not simple and not flip:return records,False
    hint="请保留本次回件，在工作台另建方案，从该方案的新初始风网修改参数，再分开提交重算结果。"
    need(simple,"反向存档同时修改了坐标，不能按单纯回件写入。"+hint)
    for r in records:
        row=rows[int(r["Unique No"])]
        for key,field,tol in (("Width","width_m",5e-6),("Height","height_m",5e-6),("kFactor","k_kg_m3",1e-9)):
            need(math.isclose(float(r[key]),row[field],rel_tol=1e-8,abs_tol=tol),
                 "风向或坐标已归一的回件同时修改了断面或摩擦系数。"+hint)
    initial=prior/M.EXPORT["ventsim"]
    proof=vent.f5_compare(original,initial,path)
    need(proof['ok'] and proof['return_sha256']==info['sha256'],
         "归一化的风量回件未通过同源、风阻、压力或守恒核对。")
    after,aligned,geo=vent.axis_snapshot(original,initial,path,complete=True)
    need(after['sha256']==info['sha256'] and geo['reversed_airways']==proof['reversed_airways'],
         "方向复核期间 VSM 已变化，请保存完毕后重试。")
    return aligned,True


def _vent(seed,base,prior,doc,path,*,guard=None):
    vent=L.mod('vent_bridge')
    info,records=vent.read(path,complete=True)
    if guard is not None:guard(info)
    initial,_=vent.read(prior/M.EXPORT["ventsim"],complete=True)
    need(info["table_sha256"]==initial["table_sha256"],"VSM 配套数据表缺失或与联用版本不一致。")
    need(not info["static_configured"],"VSM 带静态脚本，不能作为联动回件。")
    original=doc['spec']
    rows={e['airway_id']:e for e in doc['segments']}
    points=M.xyz(original)
    need(len(records)==len(rows),"VSM 新增或缺少风路，请另建会话。")
    edges=M.ways(original)
    for r in records:
        i=int(r["Unique No"])
        if i in edges:
            vent.check_selection(edges[i],r)
    records,as_saved=_saved_axes(vent,original,prior,path,records,rows,info)
    options={}
    values={}
    for r in records:
        i=int(r["Unique No"])
        need(i in rows,"VSM 编号与工作副本不同。")
        row=rows[i]
        need(uuid.UUID(r['GUID'])==uuid.UUID(row['guid']),"VSM 来源或版本不匹配，请重开最新副本。")
        need(r['Branch Name']==row['airway_name'] and r['Entry Node']==row['start_node'] and
             r['Exit Node']==row['end_node'],"VSM 名称、节点编号或方向发生变化。")
        need(all(float(r[k])==0. for k in ('Branch Flags2','Fan Type','Fan Numbers','Calc NVP Pressure')),
             "风路含额外的支路标志、风机或自然风压，须另行复核。")
        for j,key in enumerate(('start_node','end_node'),1):
            name=row[key]
            vec=[]
            for ax,old in zip("XYZ",points[name]):
                v=float(r[ax+str(j)])
                need(M.finite(v),"VSM 坐标无效。")
                vec.append(old if as_saved or abs(v-old)<=5e-6 else v)
            _update(options,'node:'+name,vec)
        for k,label,old in [('width','Width',row['width_m']),('height','Height',row['height_m']),('k','kFactor',row['k_kg_m3'])]:
            x=float(r[label]);need(M.finite(x) and x>0,"VSM 的断面或摩擦系数无效。")
            if not math.isclose(x,old,rel_tol=1e-8,abs_tol=1e-9 if k=='k' else 5e-6):
                options[f"edge:{i}:{k}"]=x
        k=float(r['kFactor']);p=float(r['Perimeter']);area=float(r['Area'])
        need(area>0 and float(r["Resistance Type"])==0 and
             math.isclose(float(r['Resistance']),k*float(r['Length'])*p/area**3,rel_tol=1e-5,abs_tol=1e-9),
             "VSM 存档风阻与当前风路的断面、长度或摩擦系数不符。")
        need(all(M.finite(float(r[f])) for f in ('Fan Power','Pressure Fan','Resistance Total')) and
             (float(r['QuantityFix'])!=0 or (float(r['Fan Power'])==0 and float(r['Pressure Fan'])==0)),
             "VSM 带有未支持的风机结果或未定义数值。")
        q=float(r['Quantity']);need(M.finite(q),"VSM 风量含异常数值。")
        values[i]=q
    before=M.fields(original)
    changes={k:x for k,x in options.items() if not M.same(before[k],x)}
    candidate=M.patch(base,original,changes)
    if as_saved:
        need(not changes,"风向归一化的回件同时修改了输入，请拆分操作。")
    else:
        checked=vent.check_geometry(candidate,path)
        need(checked["model_sha256"]==info["sha256"],"核对期间 VSM 已变化，请等待保存结束。")
    # Edits replace inputs, never their cached flows. Re-saving an unchanged result is not an observation.
    if changes:return changes,False
    same=all(abs((row["saved_m3s"] or 0.)-values[i])<=1e-8 for i,row in rows.items())
    if same:return {},False
    M.check_observation(original,values)
    return {},True


def inspect(seed,base,prior,doc,key,path,*,vent_guard=None,marker_moves=None):
    L.api().regular(path,64*1024**2)
    method={"3dmine":_mine,"strings":_mine,"solidcraft":_sc,"ventsim":_vent}[key]
    try:
        if key in ("3dmine","strings"):return method(seed,base,prior,doc,path,marker_moves=marker_moves)
        if key=="ventsim":return method(seed,base,prior,doc,path,guard=vent_guard)
        return method(seed,base,prior,doc,path)
    except (ValueError,OSError,ArithmeticError,KeyError,IndexError,TypeError,EOFError,RuntimeError,zlib.error) as exc:
        if isinstance(exc,(ValueError,L.LinkError)) and str(exc) and len(str(exc))<200 and not isinstance(exc,UnicodeError):
            raise L.LinkError(M.LABEL[key]+" · "+str(exc)) from exc
        raise L.LinkError(M.LABEL[key]+" 文件不完整、版本不匹配或仍在写入。") from exc
