"""Recheck the files in an extracted copy. Does not replace modified files."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def check(root):
    record=json.loads((root/"文件清单.json").read_bytes())
    if record.get("case")!="yunxiu" or record.get("version") not in ("2.9.1","2.9.2","2.9.3") or not record["files"]:
        raise ValueError("清单版本不匹配")
    missing=[]
    changed=[]
    for name,want in record["files"].items():
        path=root/name
        if not path.resolve().is_relative_to(root) or not path.is_file() or path.is_symlink():
            missing.append(name)
        elif digest(path)!=want:
            changed.append(name)
    print("清单内文件",len(record["files"]),"缺少",len(missing),"内容有变化",len(changed))
    if missing or changed:
        for name in (missing+changed)[:25]:print(" ·",name)
        print("请先区分工作副本中主动保存的变更和解压缺失。未还原或删除任何文件。")
        return 2
    if record["kind"]=="local":
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import verify
        m=verify.run(root,root/"工作台/skills","local")
        if record["version"] in ("2.9.2","2.9.3"):
            from check_joined import validate
            joined=validate(root)
            print("H 版回件",joined["h_projects"],"份 / 改线历史",joined["versions"],"版 / VSM 配对",joined["native_pairs"],"组")
            print("几何变化涉及",joined["moved"],"。改线后风量最大绝对差 %.9f m³/s。" % joined["max_error_m3s"])
        if record["version"]=="2.9.3":
            from check_joined import validate_shared
            shared=validate_shared(root)
            print("共模工作区",shared["sessions"],"个会话，共",shared["versions"],"版，含",shared["native_pairs"],"组原生文件。")
            print("共用",shared["shared_axes"],"段和",shared["shared_nodes"],"个节点。加宽后",shared["changed_flow"],"条风路读数变化。")
            print("加宽后风量最大绝对差 %.9f m³/s。" % shared["max_error_m3s"])
        print("井巷",m["network"]["axes"],"段 / 风路",m["ventilation"]["count"],"条 / 道路",m["roads"]["connected"],"条")
        print("井口、采场、供电、排水、压风通信和充填分支接点已核对。")
        print("初始值、另存件和工作台历史已核对。文件复核不会再次调用厂商软件进行原生解算。")
    print("交付文件一致。")
    return 0


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("root",type=Path,nargs="?",default=Path(__file__).resolve().parent.parent)
    opts=ap.parse_args()
    try:sys.exit(check(opts.root.resolve()))
    except Exception as exc:
        print("核对中断。",exc)
        sys.exit(1)
