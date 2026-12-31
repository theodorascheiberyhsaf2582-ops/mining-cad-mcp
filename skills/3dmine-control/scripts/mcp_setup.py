"""Probe a local stdio server and opt in to Codex registration without editing TOML by hand."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from report_source import _local
from design_project import require

SERVER = "mine3d"
ROOT = Path(__file__).resolve().parents[1]
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EXPECTED = {"suite_plan", "suite_build", "practice_search", "practice_start", "practice_submit", "practice_progress",
            "report_preflight", "project_build", "project_check", "design_run",
            "native_status", "native_prepare", "native_open", "native_check", "native_compare",
            "native_inspect", "native_view", "mine_menu", "practice_d01", "design_resume", "native_reopen",
            "design_status", "link_environment", "link_status", "link_build", "link_shared", "link_segments", "link_solid_check", "link_solid_build", "link_verify",
            "open_mining_desk","mining_desk_request","sync_status","sync_create","sync_apply","sync_edit","sync_restore","sync_watch",
            "sync_preview","sync_compare","sync_report","sync_batch","sync_fork","sync_open_h",
            "sync_share_preview","sync_share_fork","design_chain_preview","design_chain_build",
            "sync_air_preview","sync_air_template","sync_air_fork",
            "sync_f5_prepare","sync_f5_check","sync_f5_accept",
            "sync_live_guide","sync_live_selection","sync_live_joint","sync_live_state","sync_live_controls","sync_live_edit","sync_live_undo","sync_live_publish","sync_live_solidcraft","sync_live_files",
            "sync_quantities","sync_quantity_report",
            "cad_standards","cad_style_assess","cad_style_preview","cad_style_save_as",
            "sync_route","sync_route_preview","sync_route_lesson",
            "design_sections_preview","design_sections_save"}
CATALOG={SERVER:EXPECTED,
    "ventsim":{"vent_status","vent_example","vent_inspect","vent_report","vent_build","vent_solve","vent_check",
               "vent_from_mine","vent_verify","vent_reconcile","vent_demo","vent_static","vent_f5_prepare","vent_f5_check"},
    "hintcad":{"hint_status","hint_example","hint_inspect","hint_from_mine","hint_compare","hint_verify",
               "hint_native_prepare","hint_native_check","hint_surface_build","hint_surface_check"}}


COMBINED="mining-cad"
PROFILES={**CATALOG,COMBINED:set().union(*CATALOG.values())}


def choose_servers(states):
    """Default to one server on new installations. Never register overlapping endpoints."""
    require(set(states)==set(PROFILES),"无法确认本机 MCP 状态。")
    split=any(states[k]!="absent" for k in CATALOG)
    combined=states[COMBINED]!="absent"
    require(not (combined and split),"已有合并和分立两类配置。已保留，未重复登记。")
    return tuple(CATALOG) if split else (COMBINED,)


def command(root, server=SERVER):
    require(server in PROFILES,"未知服务。")
    root = _local(root)
    python = _local(root / "runtime/python.exe")
    script = _local(root/"scripts/mine_mcp.py" if server==SERVER else
                    root.parent/"mining-cad/scripts/suite_mcp.py" if server==COMBINED else
                    root.parent/(server+"-control")/"scripts"/(server+"_mcp.py"))
    require(python.is_file() and script.is_file(), "请先安装含 Python 的完整技能。")
    return [str(python), "-I", "-B", "-X", "utf8", str(script)]


def probe(root=ROOT,server=SERVER):
    cmd = command(root,server)
    call={"name":"practice_search","arguments":{"query":"P12"}} if server in (SERVER,COMBINED) else {
        "name":"vent_status" if server=="ventsim" else "hint_status","arguments":{}}
    req = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {},
         "clientInfo": {"name": "mine3d-check", "version": "2.9.16"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list", "params": {}},
        {"id": 3, "method": "tools/call", "params": call},
        {"id": 4, "method": "ping"},
    ]
    payload = "".join(json.dumps({"jsonrpc": "2.0", **r}, ensure_ascii=False) + "\n" for r in req)
    with tempfile.TemporaryDirectory(prefix="mine3d-probe-") as work:
        path = Path(work)
        argv = cmd + ["--workspace", str(path / "项目"), "--practice-root", str(path / "练习")]
        p = subprocess.run(argv, input=payload.encode("utf-8"), capture_output=True, creationflags=FLAGS,
                           timeout=45, cwd=path)
        require(p.returncode == 0, "MCP 进程未正常退出。" + p.stderr.decode("utf8", "replace")[-380:])
    replies = [json.loads(raw) for raw in p.stdout.decode("utf8").splitlines() if raw.strip()]
    require(len(replies) == 4 and all(x.get("jsonrpc") == "2.0" and "result" in x for x in replies),
            "MCP 回复缺失或格式不正确，请重新核对完整安装包。")
    answers = {r["id"]: r["result"] for r in replies}
    require(set(answers) == {1, 2, 3, 4} and answers[4] == {}, "MCP 请求编号不完整。")
    tools = {t["name"] for t in answers[2]["tools"]}
    needle={COMBINED:"P12","mine3d":"P12","ventsim":"Ventsim DESIGN 6","hintcad":"AutoCAD 2014"}[server]
    require(PROFILES[server]==tools and len(tools)==len(answers[2]["tools"]) and not answers[3].get("isError",False)
            and needle in json.dumps(answers[3]["content"],ensure_ascii=False)
            and answers[1]["serverInfo"]["version"]=="2.9.16",server+" 接口检查未通过。")
    return server+" MCP 本机连接通过，协议 "+answers[1]["protocolVersion"]+f"，{len(tools)} 个工具，已查询 {needle}。"


def cli_command(*args):
    exe = shutil.which("codex.exe") or shutil.which("codex")
    require(exe and Path(exe).suffix.lower() == ".exe", "未找到官方 Codex CLI。可使用本包的本地窗口，MCP 见接入说明。")
    path = Path(exe).absolute()
    require(not path.is_relative_to(Path.cwd()) and not path.is_relative_to(ROOT),
            "请从可信的 Codex 安装目录启动客户端。")
    return subprocess.run([str(path), "mcp", *args], cwd=path.parent, capture_output=True,
                          text=True, encoding="utf8", errors="replace", timeout=60, creationflags=FLAGS)


def status(root=ROOT,server=SERVER):
    require(server in PROFILES,"未知服务。")
    p = cli_command("get", server, "--json")
    if p.returncode:
        require("No MCP server named" in p.stderr and server in p.stderr, "无法查询 Codex 本机连接，已保留原设置。")
        return "absent"
    config = json.loads(p.stdout)
    tr = config.get("transport", {})
    target = command(root,server)
    if tr.get("type") != "stdio" or not tr.get("command"):
        return "conflict"
    equal = (os.path.normcase(tr["command"]) == os.path.normcase(target[0])
             and tr.get("args") == target[1:])
    if not equal:
        return "conflict"
    return "active" if config.get("enabled") is True else "disabled"


def register(root=ROOT,server=SERVER):
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    dest = _local(home / "skills" / "3dmine-control")
    require(_local(root) == dest, "请先将技能安装到 Codex，避免连接解压后的临时路径。")
    msg = probe(root,server)
    state = status(root,server)
    if state == "active":
        return msg + "\n已有相同连接，无需重复登记。"
    require(state == "absent", "已有其他或已停用的 "+server+" 配置，已保留。")
    others=tuple(CATALOG) if server==COMBINED else (COMBINED,)
    require(all(status(root,k)=="absent" for k in others),"另一种配置已存在，保留原连接且不重复登记。")
    p = cli_command("add", server, "--", *command(root,server))
    require(p.returncode == 0 and status(root,server) == "active","登记未通过，请用 codex mcp get "+server+" 核实。")
    return msg + "\n已登记 "+server+"。新开对话即可使用。仅移除连接可运行 codex mcp remove "+server+"。"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="检查或登记本机矿山建模 MCP 服务。")
    p.add_argument("op",choices=("check","register","status"),nargs="?",default="check")
    p.add_argument("--server",default=SERVER,choices=(*PROFILES,"all"))
    args=p.parse_args()
    try:
        selected=PROFILES if args.server=="all" else [args.server]
        if args.server=="all" and args.op=="register":
            selected=choose_servers({k:status(ROOT,k) for k in PROFILES})
        for name in selected:
            result={"check":probe,"register":register,"status":status}[args.op](ROOT,name)
            print(name+" "+result if args.op=="status" and args.server=="all" else result)
    except Exception as exc:
        print("未完成。"+str(exc),file=sys.stderr)
        sys.exit(1)
