"""V04 local practice in an isolated folder. Never control an editor or operate production models."""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE=Path(__file__).absolute().parent
APP=HERE.parent/"工作台"
ARCHIVE=HERE.parent/"通风设施"/"风门增阻"
SESSION="西翼通风设施八态"
REV="9e2fb3c8b35f384caf663429c0cd87cf5a3dc668db5c7601244f1d49ccc33905"
TOKEN="398A2F1D00B5"
STEPS=("基准","增阻","另存","重开","还原")
RAW=("Base008","Edit012","Save012","Open012","Back008")
HASHES=(
    "1c255a9ba7045acc10da72e798b40897baf086b25ed23740316ddecaf14a695d",
    "95f580817137e97e3d628b98ab6d33a2f1291be1a4b0292fdfa367c3ad01e2a8",
    "2f227f2b590329ce21674fd0438fc7adfd83a29715f5f5badb7206c5449eff63",
    "433f4551cb474d497129a238b04de1891c228cb218d0733eb9f29273794eaf93",
    "ad53b6695738f874e277c7e8862f7f736b5ad81b6a91c0899b2f4210fd152881")
KEY=re.compile(r"存档练习-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")
for skill in ("mining-cad","3dmine-control","ventsim-control","solidcraft-control"):
    sys.path.insert(0, str(APP/"skills"/skill/"scripts"))
import mine_link as L
from mine_link import need
import sync_store as S
import sync_live as R
import sync_model as M
import sync_live_files as B
import sync_live_resume as C
import sync_live_flows as Q
import sync_controls as Controls


def load(work):
    room=R.Room(work,SESSION,REV)
    state,spec=room.snapshot(verify=True)
    pair=B.Pair(room,state["live_revision"])
    pair.checkpoint=C.Checkpoint(room)
    pair.checkpoint.load(pair,state)
    need(room.control_lesson and pair.copies[1].token==TOKEN and len(room.index)==199 and
         room.external=={239,240,241},"请接回本题的预置副本。若已新建一组，请保留它，另开一轮练习。")
    return room,pair,state,spec


def seed():
    first=S.local(HERE/"起步")
    expected=L.data(S.file(HERE/"起步清单.json"))["files"]
    need(len(expected)==53 and S.tree(first)==expected,"起步资料不完整或有变化，请核对案例包。")
    room,pair,state,_=load(first)
    c=pair.copies[1]
    need(not state["seq"] and pair.issued==1 and not pair.accepted and c.digest()==HASHES[0]
         and pair.copies[0].digest()==pair.copies[0].sha and not M.diff(room.spec,c.read(room,HASHES[0])),
         "起步 VSM、会话或设题文件不符。")
    paths=[S.file(ARCHIVE/(name+".vsm")) for name in RAW]
    need(tuple(map(L.sha,paths))==HASHES,"五份练习存档的摘要与本版不符。")
    return first,expected,paths


def verify():
    """Independent check of the five bundled saves without a Ventsim installation."""
    first,_,paths=seed()
    room,pair,_,_=load(first)
    c=pair.copies[1]
    baseline=None
    for i,path in enumerate(paths):
        c.path,c.sha=path,HASHES[i]
        c.spec=c.read(room,c.sha)
        q=Q._diagnostic(c.spec,c)
        need(q["status"]=="compared" and q["total"]==199,"本题存档未通过全网核对。")
        rate={r["id"]:r["saved_m3s"] for r in q["rows"]}
        if i==0:
            baseline=({},c.spec,rate)
        if i in (1,2,3):
            # Grade the known teaching pair in memory, never publishing or editing a file.
            pair.flow_cache=None,q
            page=dict(q,selected=q["rows"][0].copy(),file_checks_passed=True,flow_sha256=c.sha)
            pair.flow_reference=baseline
            Q.reference(pair,c.spec,page,"flows",None)
            lesson=Controls.grade_saves(room,c.spec,baseline,page)
            need(lesson["passed"],"增阻、另存或重开的练习参照不符。")
        if i==4:
            need(c.spec==room.spec and max(abs(rate[k]-baseline[2][k]) for k in rate)<1.e-6,"还原件不符。")
        print(STEPS[i],f"V064 {rate[64]:.6f}　V074 {rate[74]:.6f}　V088 {rate[88]:.6f} m³/s")
    print("练习源文件核对通过。此处仅复核既有存档。")


def create():
    first,expected,_=seed()
    name=datetime.now().strftime("存档练习-%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:6]
    target=S.local(HERE/name)
    need(not os.path.lexists(target),"练习目录已存在。")
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".v04-") as temporary:
        draft=S.local(Path(temporary)/"data")
        for key,h in expected.items():
            src=S.file(first/key)
            dst=S.local(draft/key)
            need(src.is_relative_to(first) and dst.is_relative_to(draft) and L.sha(src)==h,"起步资料在准备期间发生变化。")
            dst.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src,dst)
        need(S.tree(draft)==expected and not os.path.lexists(target),"练习副本不完整。")
        load(draft)
        draft.rename(target)
    S.write(HERE/"当前练习.json",dict(name=name))
    return target


def current():
    value=L.data(S.file(HERE/"当前练习.json",1024)).get("name")
    need(type(value) is str and KEY.fullmatch(value),"练习编号无效。")
    work=S.local(HERE/value)
    need(work.is_dir() and work.parent==HERE,"本轮目录不存在。")
    return work


def advance(work):
    """Place the next recorded save only in an acknowledged disposable exercise editor."""
    need(os.name=="nt" and work==current(),"仅限 Windows 本轮练习目录。")
    _,_,paths=seed()
    room,pair,state,spec=load(work)
    i=pair.accepted
    need(1<=i<5,"首次请先复核上组并接回。五份已接收时，可核对结果或另开练习。")
    status=B.observe(room) or {}
    need(status.get("elsewhere") and status.get("phase")=="following" and status.get("received")==i,
         "请在工作台接回本题，等到「保存后同步」再继续。")
    old=pair.copies[1]
    target=old.path
    need(pair.issued==(1 if i==1 else 2) and state["seq"]==(0 if i==1 else 1)
         and old.sha==HASHES[i-1] and not M.diff(old.spec,spec)
         and target.name=="Network_"+TOKEN+".vsm" and target.is_relative_to(work)
         and pair._hashes()==tuple(c.sha for c in pair.copies),
         "已检测到额外保存或编辑，已保留，不切换。请核对当前练习。")
    record=S.local(work/"已读存档")
    record.mkdir(exist_ok=True)
    previous=S.local(record/(RAW[i-1]+".vsm"))
    need(not os.path.lexists(previous),"此步已执行或已读存档需要复核。")
    with tempfile.TemporaryDirectory(dir=work,prefix=".save-") as tmp:
        staged=S.local(Path(tmp)/"teaching.vsm")
        shutil.copyfile(paths[i],staged)
        need(L.sha(S.file(staged))==HASHES[i] and pair.checkpoint.current() and old.digest()==old.sha
             and room.snapshot()[0]["live_revision"]==state["live_revision"] and current()==work,
             "已有新操作，请待工作台跟上后再试。")
        # On Windows rename refuses collisions. Keep the old bytes even if a writer races us.
        target.rename(previous)
        try:
            need(L.sha(S.file(previous))==old.sha,"编辑器有改动，请先保存自己的文件。")
            staged.rename(target)
        except BaseException:
            if not os.path.lexists(target):
                previous.rename(target)
            raise
    print(f"已送入第 {i+1} 份 · {STEPS[i]}。请等工作台显示已接收 {i+1} 次。")
    if i<4:print("在「存档」内核对 V04，选择「导出全表」留下作业。")
    else:print("检查风门恢复到 0.08，V064 风量约为 2.836303 m³/s。")


def check(work):
    room,pair,state,spec=load(work)
    i=pair.accepted
    if not i:
        print("尚未接回。选择「复核上组 → 接回原组」，等收到基准后选择「记为参照」。")
        return
    need(1<=i<=5 and pair._hashes()==tuple(c.sha for c in pair.copies) and pair.copies[1].sha==HASHES[i-1]
         and not M.diff(spec,pair.copies[1].spec),"检测到编辑或待处理的保存，先核对同步状态。")
    page=Q.page(pair,spec,1,None,64,full=True)
    need(page["file_checks_passed"],"本次存档未通过核对。")
    print("当前进度",f"{i}/5",STEPS[i-1],f"V064 {page['selected']['saved_m3s']:.6f} m³/s")
    if i==1:
        print("请记为参照，保持连接，回到案例包运行「下一份练习存档」。")
        return
    for j in range(i-1):
        need(L.sha(S.file(work/"已读存档"/(RAW[j]+".vsm")))==HASHES[j],"已读存档有变化，请保留练习并核对。")
    if i==5:
        need(not state["delta"] and spec==room.spec and pair.issued==3,"练习尚未还原。")
        print("五份存档已接收，基准输入已恢复。")
    else:
        print("可在工作台核对 V04 并导出全表。第 5 份还原后，本次风量应与参照一致。")
    print("此处只复核进度。V04 的 6 项评分在工作台或 MCP 中完成。")


def main():
    need(len(sys.argv)==2 and sys.argv[1] in ("verify","prepare","start","next","new","check"),"练习命令无效。")
    action=sys.argv[1]
    if action=="verify":
        verify()
        return
    has=os.path.lexists(HERE/"当前练习.json")
    if action in ("check","next") and not has:
        print("先双击「打开存档练习.cmd」。")
        return
    work=create() if action in ("prepare","new") or not has else current()
    print("本轮",work.name)
    if action=="check":check(work)
    elif action=="next":advance(work)
    elif action!="prepare":
        app=S.file(APP/"矿山模型工作台.exe")
        need(L.data(APP/"checksums.json")["files"][app.name]==L.sha(app),"工作台程序摘要不符。")
        subprocess.Popen([str(app),"--workspace",str(work),"--live",SESSION,"--airway","64"],cwd=APP,close_fds=True)


if __name__=="__main__":
    try:main()
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,IndexError) as exc:
        print("本步未完成。",str(exc).splitlines()[0][:180] or "请核对练习目录。")
        sys.exit(1)
