"""Offline editor-pair exercise for the local two-case kit. No office or CAD UI automation."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = Path(__file__).absolute().parent
APP = HERE.parent / "工作台"
SESSION = "西翼调坡加宽风网"
REV = "c617b579f60f6000f1e0086df3b6ef34358f1504820c56c7d72008c50e153b91"
TOKEN = "8D2242ABD59B"
SAVES = ("1ef8c04e4a998b5652d42c29d1241ef3e0f57f513f5a0240ddae391e617f8ddd",
         "d5039baccfc18609f60ada26f4ac44cc539d66c8f2d3447b887469a95a91804e")
KEY = re.compile(r"练习-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")
for skill in ("mining-cad","3dmine-control","ventsim-control","solidcraft-control"):
    sys.path.insert(0, str(APP/"skills"/skill/"scripts"))
import mine_link as L
from mine_link import need
import sync_store as S
import sync_live as R
import sync_model as M
import sync_live_files as B
import sync_live_resume as C


def inspect(work):
    room = R.Room(work, SESSION, REV)
    state,spec = room.snapshot(verify=True)
    need(len(room.index) == 199 and room.external == {239,240,241}, "练习风网有变化。")
    pair = B.Pair(room,state["live_revision"])
    pair.checkpoint = C.Checkpoint(room)
    pair.checkpoint.load(pair,state)
    need(pair.copies[0].token == TOKEN, "本题要接回预置副本。你已新建另一组，可保留当前文件并选择「再练一次」。")
    return room,pair,state,spec


def untouched(work):
    room,pair,state,_ = inspect(work)
    need(state["seq"] == 0 and pair.issued == 1 and pair.accepted == 0 and pair._hashes() == SAVES,
         "起点不符，请检查案例包。")
    patches = [M.diff(room.spec,c.read(room,h)) for c,h in zip(pair.copies,SAVES)]
    need(patches == [{"node:H11":[-235,350,976]}, {"edge:64:width":5.4}], "起点没有两项指定修改。")


def make():
    """Never reuse a mutable directory. Activate a new attempt only after validation."""
    seed = S.local(HERE/"起步")
    untouched(seed)
    name = datetime.now().strftime("练习-%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:6]
    target = S.local(HERE/name)
    need(not os.path.lexists(target), "练习目录已存在。")
    expected = L.data(HERE/"起步清单.json")["files"]
    seen = {}
    with tempfile.TemporaryDirectory(prefix=".prepare-",dir=HERE) as d:
        part = S.local(Path(d)/"work")
        for src in seed.rglob("*"):
            p = S.local(src)
            if p.is_dir():
                continue
            key = p.relative_to(seed).as_posix()
            actual = L.sha(S.file(p))
            need(expected.get(key) == actual, "起步资料有变化，请重新解压教学包。")
            dst = S.local(part/key)
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,dst)
            seen[key] = L.sha(S.file(dst))
        need(len(seen) == 57 and expected == seen, "起步文件核对失败。")
        untouched(part)
        need(not os.path.lexists(target), "练习目录被占用。")
        part.rename(target)
    S.write(HERE/"当前练习.json",dict(name=name))
    return target


def selected():
    name = L.data(HERE/"当前练习.json",1024).get("name")
    need(type(name) is str and KEY.fullmatch(name), "练习编号无效，请核对当前练习。")
    work = S.local(HERE/name)
    need(work.is_dir() and work.parent == HERE, "练习目录不存在。")
    return work


def grade(work):
    room,pair,state,spec = inspect(work)
    status = B.observe(room) or {}
    ready = not status.get("elsewhere") or status.get("phase") == "following"
    need(ready, "正在接收或等待处理冲突，请回到工作台核对，稍后再试。")
    saved = pair._hashes()
    if pair.accepted == 0:
        untouched(work)
        print("尚未接回。进入「联动 → 复核上组」，应有两份待接收副本，核对批号后点「接回原组」。")
        return 0
    need(saved == tuple(c.sha for c in pair.copies), "还有未接收的保存，请等工作台合并后再核对。")
    need(pair.latest["live_revision"] == state["live_revision"],"草稿已更新，请先等到「保存后同步」。")
    before = B._compare(pair,spec,1,0)
    after = B._compare(pair,spec,pair.issued,0)
    target = {"node:H11":[-235,350,976],"edge:64:width":5.4}
    pair_ok = (pair.accepted == 2 and saved[:2] == SAVES and pair.issued == 2
               and state["seq"] == 1 and state["events"][-1]["source"] == "paired")
    latest = pair.copies[-2:]
    output_ok = (pair.latest["airways"] == 199 and pair.latest["solids"] == 196 and after["total"] == 0
                 and state["delta"] == target and all(c.sha == pair.latest["digests"][c.app]
                 and not M.diff(spec,c.read(room,c.sha,initial=True)) for c in latest))
    old_ok = (before["counts"] == {"3dmine":0,"ventsim":1}
              and before["rows"][0]["airways"] == [58,64]
              and before["rows"][0]["saved"] == [-235,350,970] and before["rows"][0]["draft"] == target["node:H11"])
    criteria = [(pair_ok,"同一次接回两份原始保存，新生成第二组"),
                (M.xyz(spec)["H11"] == target["node:H11"],"V058 和 V064 的共点 H11 标高为 976 m"),
                (M.ways(spec)[64]["width"] == 5.4,"V064 宽度为 5.4 m"),
                (old_ok,"第 1 组仅 VSM 的 H11 标高仍为 970 m"),
                (output_ok,"新组有 199 条风路、196 个实体，复读输入和目标草稿一致")]
    need(pair.checkpoint.current() and pair._hashes() == saved and
         room.snapshot(verify=True)[0]["live_revision"] == state["live_revision"],"核对期间收到新保存，请重试。")
    for passed,label in criteria:
        print("通过" if passed else "待核对",label)
    score = sum(ok for ok,_ in criteria)
    print(f"本题 {score}/5。只核对本次保存的模型输入。原生风流解算另行核对。")
    return score


def main():
    need(len(sys.argv)==2 and sys.argv[1] in ("check","start","new","prepare","verify"),"练习命令无效。")
    action = sys.argv[1]
    if action == "verify":
        untouched(S.local(HERE/"起步"))
        print("起步副本核对通过。已识别两份实机保存，V058、V064 共点和断面符合练习。")
        return
    if action == "check" and not os.path.lexists(HERE/"当前练习.json"):
        print("请先双击「打开接回练习.cmd」，按第 201 页操作。")
        return
    work = make() if action in ("new","prepare") or not os.path.lexists(HERE/"当前练习.json") else selected()
    print("本次练习",work.name)
    if action == "check":
        grade(work)
    elif action != "prepare":
        # Only launch the bundled desk on explicit start/new. Never open a native editor.
        app = S.file(APP/"矿山模型工作台.exe")
        config = L.data(APP/"checksums.json")
        need(config["files"][app.name] == L.sha(app),"工作台程序校验失败，请重新解压。")
        subprocess.Popen([str(app),"--workspace",str(work),"--live",SESSION,"--airway","64"],
                         cwd=APP,close_fds=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError,RuntimeError,OSError,KeyError,TypeError,IndexError) as exc:
        print("本次未完成。",str(exc).splitlines()[0][:180] or "请核对教学包。")
        sys.exit(1)
