"""Read-only grading of synthetic route exercises against immutable teaching inputs."""
from __future__ import annotations

import math

from mine_link import need
import sync_alignment as R
import sync_model as M
import sync_scenarios as C

TOL_M = 0.0005
TITLES = {"demo": "星岚教学矿", "yunxiu_physical": "云岫实体井巷", "yunxiu_air": "云岫通风教学"}
LESSONS = (
    ("G01", "demo", "单点改线", ["D","J"], "point",
     "只把 D 向东移 0.75 m，保留其北坐标和高程。", "在节点页调整东坐标，留意所有接入 D 的井巷。"),
    ("G02", "demo", "整段平移", ["D","J"], "shift",
     "把 D 至 J 的两个端点同时向东移 1 m、向南移 2 m，保持高程和断面。", "整线平移只移动所选节点。南移用负的北坐标增量。"),
    ("G03", "demo", "弯道连续调坡", ["C","D","J"], "grade",
     "从 C 经 D 到 J，固定 C 高程，设连续上坡 1.5%。", "按所选顺序的累计水平距离计算。最终高差不等于三维轴长乘坡度。"),
    ("G04", "demo", "固定首尾高程", ["C","D","J"], "interpolate",
     "从 C 经 D 到 J，固定 C 和 J，只调整 D 高程，使两段坡度一致。", "两端定高按水平投影插值，不能把 D 简单放在首尾高程中点。"),
    ("G05", "demo", "两段统一断面", ["C","D","J"], "section",
     "把 C 至 D、D 至 J 的两段统一为宽 4.5 m、高 3.25 m，位置和摩擦系数不动。", "统一断面会作用于当前路线的每一段。"),
    ("G06", "yunxiu_physical", "分层定位与加宽", ["T21","J2"], "point",
     "在 +840 m 中段把 T21 向东移 4 m，再把 V088 加宽到 5.6 m。", "同一平面位置有五个中段。按高程选择 T21，只对 T21 至 J2 这段改宽。"),
    ("G07", "yunxiu_air", "原配风网调坡", ["R20","T21","J2"], "grade",
     "用云岫通风原配图，从 R20 经 T21 到 J2 连续上坡 1.5%，首点固定。", "此题从未改线的原配风网开始。保留三条外部计算边界，风量只作独立试算。"),
    ("G08", "yunxiu_physical", "改线、调坡与局部断面", ["R20","T21","J2"], "point",
     "先把 T21 向东移 4 m，再从 R20 经 T21 到 J2 按 1.5% 上坡，最后只将 V088 加宽到 5.6 m。",
     "调坡以改线后的水平距离为准。局部加宽可用 V088 定位，保持 V084 原宽。"),
)


def catalogue():
    return [dict(code=code,title=title,source=src,model=TITLES[src],nodes=nodes[:],method=method,
                 prompt=prompt,hint=hint,create_args=({"demo":True} if src=="demo" else {"example":src}))
            for code,src,title,nodes,method,prompt,hint in LESSONS]


def _goals(code):
    # Independent reference arithmetic. Do not derive the answers with the editor.
    ramp = math.hypot(26,24)
    return {
        "G01":{"node:D":[8.75,24,111]},
        "G02":{"node:D":[9,22,111],"node:J":[35,22,111]},
        "G03":{"node:D":[8,24,105+.015*ramp],"node:J":[34,24,105+.015*(ramp+26)]},
        "G04":{"node:D":[8,24,105+6*ramp/(ramp+26)]},
        "G05":{f"edge:{i}:{k}":val for i in (3,11) for k,val in (("width",4.5),("height",3.25))},
        "G06":{"node:T21":[-231,40,840],"edge:88:width":5.6},
        "G07":{"node:T21":[-235,40,841.575],"node:J2":[-187,40,842.295]},
        "G08":{"node:T21":[-231,40,841.635],"node:J2":[-187,40,842.295],"edge:88:width":5.6},
    }[code]


def _reference(lesson,base):
    origin = {k:v for k,v in base.items() if k!="forked_from"}
    if lesson["source"]=="demo":
        need(M.digest(origin)==M.digest(M.example()), "本题只核对星岚原配教学模型或其分支。")
    else:
        M.check_training(lesson["source"],base)
    return origin["spec"]


def _score(code, reference, candidate):
    goals = _goals(code)
    fields,original = M.fields(candidate),M.fields(reference)
    difference = M.diff(reference,candidate)
    details = []
    for key, target in goals.items():
        actual = fields[key]
        node = key.startswith("node:")
        error = math.dist(actual, target) if node else abs(actual-target)
        details.append(dict(field=key,label=M.describe(key),original=original[key],actual=actual,target=target,
                            error_m=error,passed=error<=TOL_M+1e-10))
    extras = sorted(difference.keys()-goals.keys())
    # A full ENZ target is used for every required position. Other parameters
    # must match the untouched teaching basis, including the friction factors.
    count = sum(q["passed"] for q in details)+int(not extras)
    return dict(passed=count==len(details)+1,matched=count,total=len(details)+1,
                details=details,extra_count=len(extras),
                extra=[dict(field=k,label=M.describe(k),original=original[k],actual=fields[k]) for k in extras[:16]],
                tolerance_m=TOL_M)


def request(work,*,code=None,session=None,revision=None,changes=None):
    if code is None:
        need(session is None and revision is None and changes is None,"请同时指定练习编号。")
        return dict(ok=True,read_only=True,items=catalogue())
    lesson = next((x for x in catalogue() if x["code"]==code),None)
    need(lesson,"请选择 G01 至 G08 的图上改线实训。")
    if session is None and revision is None and changes is None:
        return dict(ok=True,read_only=True,lesson=lesson)
    need(type(session) is str and type(revision) is str,"核对模型需要会话及当前版本摘要。")
    with C._current(work,session,revision) as (_,base,fetch,_):
        tag,doc = fetch()
        reference = _reference(lesson,base)
        proposed = doc["spec"] if changes is None else C._modified(base,doc,changes)
        result = _score(code,reference,proposed)
        profile = R.Alignment(base,doc,lesson["nodes"]).profile()
        out = dict(ok=True,read_only=True,lesson=lesson,source=tag,grading=result,
                   stage="saved" if changes is None else "draft",teaching=True,
                   production_approval=False,native_solver_verified=False)
        out["focus_id"] = profile["legs"][0]["airway_id"]
    if result["passed"]:
        if changes is not None:
            plan = C.preview(work,session,revision,changes)
            out.update(preview_sha256=plan["preview_sha256"],impact=plan["summary"])
        else:
            import sync_quantities as Q
            checked = Q.review(work,session,revision)
            out.update(quantity_sha256=checked["quantity_sha256"],quantities=checked["summary"])
    return out
