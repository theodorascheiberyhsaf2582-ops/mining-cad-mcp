"""Read-only teaching data from three archived Linxi runs, independent of user workspaces."""
from __future__ import annotations
from pathlib import Path
from hashlib import sha256
import json

HERE = Path(__file__).resolve().parent
PIN = "22b6e9a9acdc561a8ea4a3e076997e8dddefde1791e4fe32eb0ca57031ab8e9f"


def archive():
    raw = (HERE/"linxi/f5.json").read_text("utf8")
    if sha256(raw.encode()).hexdigest() != PIN:
        raise ValueError("林溪通风教学存档与发行版不一致。")
    return json.loads(raw)


def parts():
    data = json.dumps(archive(), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    js = (HERE/"wind_lab.js").read_text("utf8").replace("</script", "<\\/script")
    if "<" in data:
        raise ValueError("林溪教学数据含意外标记。")
    return ('<style>'+(HERE/"wind_lab.css").read_text("utf8")+'</style>',
            '<script type="application/json" id="linxiWindData">'+data+'</script><script>'+js+'</script>')


def standalone():
    css, script = parts()
    return """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; object-src 'none'; form-action 'none'; base-uri 'none'; connect-src 'none'">
<title>林溪 · 增阻与加宽试验</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eef3ef;color:#183531;font:14px/1.5 "Microsoft YaHei UI",sans-serif}
main{padding:clamp(12px,3vw,34px);max-width:900px;margin:clamp(0px,2vw,31px) auto;background:white;border-radius:14px;box-shadow:0 12px 40px #1835310c}
header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:19px;padding-bottom:12px;border-bottom:1px solid #d9e6df}
h1{font-size:clamp(18px,3vw,25px);margin:0}a{font-size:13px;color:#12695c;text-decoration:none}a:hover{text-decoration:underline}
</style>"""+css+"""</head><body>
<main><header><h1>林溪矿区　/　增阻与加宽</h1><a href="index.html">返回矿块与井巷 ↗</a></header>
<div id="windPanel" class="lxw"><noscript>请在启用 JavaScript 的浏览器中打开。</noscript></div></main>"""+script+"""
<script>window.LinxiWind(document.getElementById('windPanel'));</script></body></html>"""
