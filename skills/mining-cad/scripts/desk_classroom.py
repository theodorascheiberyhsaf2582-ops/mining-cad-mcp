"""The in-panel classroom reuses the same validated local exercises and append-only records as MCP."""
from __future__ import annotations

import os
from pathlib import Path

import mine_mcp as api
import practice as P


def request(home,desktop,packet):
    api.need(type(packet) is dict and set(packet)=={"task","args"} and type(packet["task"]) is str
             and type(packet["args"]) is dict,"请选择练习中心提供的操作。")
    task,params=packet["task"],packet["args"]
    root=P.rootpath(api.root(Path(home) if home is not None else P.DEF_HOME))
    with api.guarded_records():
        if task=="reveal":
            api.need(desktop and set(params)=={"code","round_id","target"},"此操作仅可在桌面工作台中使用。")
            api.validate("code",params["code"],api.CODE)
            api.validate("round_id",params["round_id"],api.ROUND)
            target=params["target"]
            api.need(target in ("folder","materials","submission"),"仅能打开本轮练习目录。")
            live=api.local(P.session(params["code"],root,params["round_id"]))
            path=api.local(live/{"folder":"","materials":"材料","submission":"提交"}[target])
            api.need(live.is_relative_to(root) and path.is_relative_to(live) and path.is_dir(),"本轮目录不可用。")
            os.startfile(path,"explore")
            return dict(ok=True)
        allowed={"search":api.search,"start":api.start,"submit":api.submit,"progress":api.progress,"d01":api.d01}
        api.need(task in allowed,"练习中心不支持这项操作。")
        args=api.arguments("practice_"+task,params)
        if task=="search":return api.search(**args)
        result=allowed[task](root,**args)
        if task=="start":
            result["folder_submission"]=params["code"] in P.tables.DRILL
            result["progress"]=api.progress(root,params["code"])["items"][0]
        return result
