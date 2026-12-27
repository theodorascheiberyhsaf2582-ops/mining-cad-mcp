"""Small private stdio client for the pinned SolidCraft 0.72.0 MCP.
Only the typed mine adapter below exposes operations. No generic tool proxy.
"""
from __future__ import annotations

import json
import queue
import subprocess
import threading
from pathlib import Path

import drift_solid as ds


class CadError(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise CadError(message)


def verified(folder):
    cli, why = ds._engine(None)
    require(cli, why)
    ds._run(cli, folder, "--version")
    return cli


def _feed(stream, responses):
    try:
        for line in stream:
            responses.put(json.loads(line))
    except (OSError, ValueError):
        pass
    finally:
        responses.put(None)


class Client:
    """One synchronous owner. Always explicit desktop or explicit isolated kernel."""
    def __init__(self, folder, *, port=None, model=None, timeout=30):
        self.folder = Path(folder).resolve(strict=True)
        self.port, self.timeout = port, timeout
        self.seq, self.responses = 0, queue.Queue()
        cli = verified(self.folder)
        args = [cli, "mcp", "--structured", "--require-allow-path", "--allow-path", self.folder]
        if port is None:
            args += ["--headless"]
            if model is not None:
                path = Path(model).resolve(strict=True)
                require(path.parent == self.folder and path.suffix.lower() == ".sc", "无效测试文档。")
                args += ["--in", path]
        else:
            require(type(port) is int and 1024 <= port <= 65535 and model is None, "无效的本机文档端口。")
            args += ["--connect", f"127.0.0.1:{port}"]
        self.proc = subprocess.Popen(args, cwd=self.folder, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=_feed, args=(self.proc.stdout, self.responses), daemon=True)
        self.reader.start()
        try:
            self.info = self.rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                                 clientInfo={"name":"mining-cad-live", "version":"1.0"})
            require(self.info.get("serverInfo",{}).get("version") == "0.72.0", "SolidCraft MCP 版本已变更。")
            require(self.info.get("protocolVersion") in ("2025-06-18","2025-11-25","2025-03-26"),
                    "SolidCraft MCP 协议与当前连接不兼容。")
            self.rpc("notifications/initialized")
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        # The CLI belongs to us. Never terminate or close an open CAD editor.
        p = self.proc
        if not p.stdin.closed:
            try:
                p.stdin.close()
            except OSError:
                pass
        try:
            p.wait(timeout=1.8)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=2)
        self.reader.join(timeout=1)
        p.stdout.close()

    def rpc(self, method, **params):
        self.seq += 1
        request = dict(jsonrpc="2.0", method=method, params=params)
        if not method.startswith("notifications/"):
            request["id"] = self.seq
        try:
            self.proc.stdin.write((json.dumps(request, allow_nan=False)+"\n").encode())
            self.proc.stdin.flush()
            if "id" not in request:
                return None
            for _ in range(64):
                msg = self.responses.get(timeout=self.timeout)
                require(isinstance(msg, dict), "SolidCraft 连接已关闭。请核对当前文档。")
                if "id" not in msg:
                    continue
                require(msg.get("id") == self.seq, "SolidCraft 回执序号不符，已停止传输。")
                if "error" in msg:
                    raise CadError("SolidCraft MCP 拒绝请求。" + str(msg["error"])[:280])
                return msg["result"]
            raise CadError("SolidCraft 状态更新过多，请核对当前文档。")
        except (OSError, ValueError, KeyError, queue.Empty) as e:
            raise CadError("SolidCraft 暂无有效回执。操作结果未知，请核对文档，勿直接重发。") from e

    def tool(self, name, **args):
        res = self.rpc("tools/call", name=name, arguments=args)
        text = "\n".join(t.get("text","") for t in res.get("content",[]) if t.get("type")=="text")
        if res.get("isError"):
            raise CadError("SolidCraft 操作被拒。" + text[:440])
        if isinstance(res.get("structuredContent"),dict):
            value = res["structuredContent"]
            return value.get("result",value)
        try:
            return json.JSONDecoder().raw_decode(text.strip())[0]
        except ValueError as e:
            raise CadError("SolidCraft 未返回结构化数据。" + text[:160]) from e

    def cmd(self, command, document=None, **params):
        args = dict(id=command, params=params)
        if document is not None:
            args["document"] = document
        return self.tool("call_command", **args)
