"""Replay recorded saves only in a new copy of the local west teaching case."""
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
SESSION="西翼通风设施八态"
REV="9e2fb3c8b35f384caf663429c0cd87cf5a3dc668db5c7601244f1d49ccc33905"
MANIFEST="405577444d870366e1189a8365fead5604151c2f40503f92bdca2e469877ee4e"
KEY=re.compile(r"定位练习-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")
STEPS={
    3:(3,"Icons_1A5E326B86B1.vsm","d0312b29b415a2b256777278f466d6c68e2976af591ae88eda6ab1080ddba8f2",
       "a2fca1ad47b8d3bca70652cd6c395ccbdfc543e444cc897acd78faf8db9fdc7a"),
    4:(0,"Sites_A27BE47E410C.3ds","e82476c8821da41a7c7b015fe91cfe26e582bdf47119f940f1f0890822418c9f",
       "a54158265486219b3fca63a67b11a97d2c75cca7fe526ea4541142184a67d98f"),
}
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


def current():
    name=L.data(S.file(HERE/"当前练习.json",1024)).get("name")
    need(type(name) is str and KEY.fullmatch(name),"练习编号无效。")
    folder=S.local(HERE/name)
    need(folder.is_dir() and folder.parent==HERE,"找不到对应的练习。")
    return folder


def inspect(work):
    room=R.Room(work,SESSION,REV)
    state,spec=room.snapshot(verify=True)
    pair=B.Pair(room,state["live_revision"])
    pair.checkpoint=C.Checkpoint(room)
    pair.checkpoint.load(pair,state)
    i=pair.accepted
    need(room.control_lesson and len(room.index)==199 and room.external=={239,240,241} and pair.sites
         and i in (3,4,5) and pair.issued==i and state["seq"]==i-1 and len(pair.copies)==2*i
         and pair.copies[4].token=="071FA2EEA471"
         and pair.copies[4].sha=="23c8d507590b8ca641a8e5c3762748a3f8f10c79265c9f7b59cb9ec143845853"
         and pair._hashes()==tuple(c.sha for c in pair.copies),
         "本组不是定位练习，或还有保存未接收。请保留已有编辑，检查工作台的接收状态。")
    expected=room.spec
    e=M.ways(room.spec)
    ratios={3:{64:.5,71:.5,74:.5,88:.5,132:.5},4:{64:.6},5:{}}[i]
    if ratios:
        expected=room.patch(room.spec,{f"edge:{u}:control":dict(e[u]["control"],position=p)
                                       for u,p in ratios.items()})
    need(not M.diff(spec,expected) and not M.diff(spec,pair.copies[-1].spec) and
         not M.diff(spec,pair.copies[-2].spec) and (i<5 or (not state["delta"] and spec==room.spec)),
         "当前模型和练习记录不一致，已保留。要从头开始请另开定位练习。")
    for step,(index,name,before,after) in STEPS.items():
        c=pair.copies[index]
        need(c.path.name==name and c.path.is_relative_to(work) and c.sha==(after if i>step else before),
             "本轮已出现练习之外的编辑。")
        if i>step:
            need(L.sha(S.file(work/"已读定位"/name))==before,"练习原始保存件有变化。")
    return room,pair,state,spec


def seed():
    path=S.file(HERE/"起步清单.json")
    need(L.sha(path)==MANIFEST,"起步清单已变化。")
    expected=L.data(path)["files"]
    first=S.local(HERE/"起步")
    need(len(expected)==63 and S.tree(first)==expected,"起步文件不完整或已修改。")
    for _,name,_,dest in STEPS.values():
        need(L.sha(S.file(HERE/name))==dest,"还原文件与原始记录不符。")
    return first,expected


def create():
    first,expected=seed()
    name=datetime.now().strftime("定位练习-%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:6]
    target=S.local(HERE/name)
    need(not os.path.lexists(target),"练习目录已存在。")
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".site-") as temporary:
        draft=S.local(Path(temporary)/"data")
        for key,h in expected.items():
            src=S.file(first/key)
            dst=S.local(draft/key)
            need(src.is_relative_to(first) and dst.is_relative_to(draft) and L.sha(src)==h,"起步文件已变化。")
            dst.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src,dst)
        need(S.tree(draft)==expected and not os.path.lexists(target),"练习副本不完整。")
        inspect(draft)
        draft.rename(target)
    S.write(HERE/"当前练习.json",dict(name=name))
    return target


def advance(work):
    need(os.name=="nt" and current()==work,"只在本轮 Windows 练习目录复演。")
    seed()
    room,pair,state,_=inspect(work)
    i=pair.accepted
    need(i in STEPS,"第 5 组已经还原，运行「核对定位练习」。")
    status=B.observe(room) or {}
    need(status.get("elsewhere") and status.get("phase")=="following" and status.get("received")==i,
         "请先在工作台点「复核上组 → 接回原组」，等出现「保存后同步」。")
    index,name,before,after=STEPS[i]
    c=pair.copies[index]
    target=S.file(c.path)
    folder=S.local(work/"已读定位")
    folder.mkdir(exist_ok=True)
    previous=S.local(folder/name)
    need(not os.path.lexists(previous),"本步已操作，等工作台接收后再试。")
    with tempfile.TemporaryDirectory(dir=work,prefix=".site-") as tmp:
        staged=S.local(Path(tmp)/name)
        shutil.copyfile(S.file(HERE/name),staged)
        need(L.sha(S.file(staged))==after and pair.checkpoint.current() and current()==work
             and pair._hashes()==tuple(p.sha for p in pair.copies)
             and room.snapshot()[0]["live_revision"]==state["live_revision"],"另有改动，未覆盖。")
        # Windows rename fails on collision. Retain the original, even if the editor races us.
        target.rename(previous)
        try:
            need(L.sha(S.file(previous))==before,"练习副本被修改，保留现状。")
            staged.rename(target)
        except BaseException:
            if not os.path.lexists(target):
                previous.rename(target)
            raise
    print("已送入 Ventsim 的备份，等待第 4 组，V064 应回到 60%。" if i==3 else
          "已送入 3DMine 的撤销保存，等待第 5 组，V064 应回到 37%。")


def check(work):
    room,pair,_,spec=inspect(work)
    i=pair.accepted
    positions=M.ways(spec)
    print("第",i,"组　8 处设施和 199 条风路输入与本步一致。")
    print("　".join(f"V{u:03d} {positions[u]['control']['position']*100:g}%" for u in (64,71,74,88,132)))
    if i in (3,5):
        q=Q.page(pair,spec,2 if i==3 else 1,None,74,full=True)
        need(q["status"]=="compared" and q["file_checks_passed"] and q["total"]==199 and
             q["selected"]["saved_m3s"]==0,"预置的存档风量与本轮输入未通过核对。")
        print("存档核对通过。V074 风量 0，最大风量差",f"{q['max_abs_delta_m3s']:.8f} m³/s。")
    if i==3:print("选 V074 和 V132，核对平面同点、高程分别为 970 和 810 米。")
    if i<5:print("请接回或保持连接，再运行「下一步定位练习」。")
    else:print("已回到八态基准。可在工作台核对 V02，再停止同步。")
    print("本练习重放教学文件，未重新操作原厂软件或执行 F5。")


def main():
    need(len(sys.argv)==2 and sys.argv[1] in ("verify","prepare","start","next","new","check"),"命令无效。")
    action=sys.argv[1]
    if action=="verify":
        first,_=seed()
        check(first)
        return
    has=os.path.lexists(HERE/"当前练习.json")
    if action in ("check","next") and not has:
        print("请先双击「打开定位练习.cmd」。")
        return
    work=create() if action in ("prepare","new") or not has else current()
    print("当前练习",work.name)
    if action=="check":check(work)
    elif action=="next":advance(work)
    elif action!="prepare":
        app=S.file(APP/"矿山模型工作台.exe")
        need(L.data(S.file(APP/"checksums.json"))["files"][app.name]==L.sha(app),"工作台程序摘要不符。")
        subprocess.Popen([str(app),"--workspace",str(work),"--live",SESSION,"--airway","74"],cwd=APP,close_fds=True)


if __name__=="__main__":
    try:main()
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,IndexError) as exc:
        print("本步未完成。",str(exc))
        raise SystemExit(1)
