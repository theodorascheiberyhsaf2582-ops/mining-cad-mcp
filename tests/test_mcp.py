"""End-to-end stdio checks, using only isolated folders and built-in teaching inputs.

Run with the portable python.exe -I -B -X utf8 tests/test_mcp.py.
Set MINE_MCP_TEST_SCRIPT to an alternative copy of mine_mcp.py when packaging.
"""
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if (ROOT / "src/skills/3dmine-control").is_dir():
    ROOT = ROOT / "src"
PYTHON = ROOT / "skills/3dmine-control/runtime/python.exe"
SERVER = Path(os.environ.get("MINE_MCP_TEST_SCRIPT", ROOT / "skills/3dmine-control/scripts/mine_mcp.py")).resolve()
PROTOCOL = "2025-11-25"


def snapshot(path):
    return {p.relative_to(path): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in path.rglob("*") if p.is_file()}


class Pipe:
    def __init__(self, where):
        self.work, self.home = where / "项目", where / "练习"
        self.menu = where / "模拟H/common/cui/3dmine_profile_chinese/00_标准界面"
        env = dict(os.environ, THREEDMINE_HOME=str(where / "模拟H"), THREEDMINE_TUTORIAL=str(where / "教程"))
        self.proc = subprocess.Popen([str(PYTHON), "-I", "-B", "-X", "utf8", str(SERVER),
                                      "--workspace", str(self.work), "--practice-root", str(self.home)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.n = 0

    def send(self, obj):
        raw = obj if type(obj) is bytes else json.dumps(obj, ensure_ascii=False).encode("utf8")
        self.proc.stdin.write(raw + b"\n")
        self.proc.stdin.flush()

    def receive(self):
        line = self.proc.stdout.readline()
        assert line and line.endswith(b"\n"), (line, self.proc.poll())
        return json.loads(line.decode("utf8"))

    def rpc(self, method, params=None, *, error=None):
        self.n += 1
        uid = self.n if self.n % 2 else "请求" + str(self.n)
        self.send(dict(jsonrpc="2.0", id=uid, method=method, params={} if params is None else params))
        result = self.receive()
        assert result["jsonrpc"] == "2.0" and result["id"] == uid, result
        if error is not None:
            assert result["error"]["code"] == error, result
            return
        assert "result" in result and "error" not in result, result
        return result["result"]

    def hello(self, asked=PROTOCOL, expected=None):
        info = self.rpc("initialize", dict(clientInfo=dict(name="isolated-qa", version="1.0"),
                                           capabilities={}, protocolVersion=asked))
        self.version = info["protocolVersion"]
        assert self.version == (expected or asked), info
        assert set(info["capabilities"]) == {"tools","resources"}
        self.rpc("tools/list", error=-32002)
        self.send(dict(jsonrpc="2.0", method="notifications/initialized"))
        assert self.rpc("ping") == {}

    def tool(self, tool, *, fail=False, **args):
        result = self.rpc("tools/call", dict(name=tool, arguments=args))
        assert result["isError"] is fail, (tool, result)
        assert len(result["content"]) == 1 and result["content"][0]["type"] == "text"
        text = result["content"][0]["text"]
        if fail:
            assert "structuredContent" not in result
            return text
        value = json.loads(text)
        if self.version == "2025-03-26":
            assert "structuredContent" not in result
        else:
            assert result["structuredContent"] == value
        return value

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            raise
        tail, errors = self.proc.stdout.read(), self.proc.stderr.read()
        self.proc.stdout.close()
        self.proc.stderr.close()
        assert not tail and not errors and self.proc.returncode == 0, (tail, errors, self.proc.returncode)


class StdioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE, prefix="隔离-")
        self.tmp = Path(tmp.name).resolve()
        assert self.tmp.parent == HERE
        self.addCleanup(tmp.cleanup)
        self.pipe = Pipe(self.tmp)
        self.addCleanup(self.pipe.close)
        self.call = self.pipe.tool
        self.work, self.home = self.pipe.work, self.pipe.home

    def test_protocol(self):
        c = self.pipe
        c.rpc("tools/list", error=-32002)
        c.rpc("initialize", {}, error=-32602)
        c.hello("2099-01-01", PROTOCOL)
        c.rpc("initialize", {}, error=-32600)
        c.rpc("not-supported", error=-32601)
        c.rpc("tools/call", dict(name="exec"), error=-32602)
        c.rpc("tools/call", dict(name="mine_menu", arguments=[]), error=-32602)
        c.rpc("tools/list", dict(cursor="no"), error=-32602)
        for value, code in [(b"\xff", -32700), (b'{"a":1,"a":2}', -32700), (b"NaN", -32700),
                            ([], -32600), (1, -32600), (dict(jsonrpc="2.0", id=None, method="ping"), -32600),
                            (b"x" * 1_100_000, -32600)]:
            c.send(value)
            error = c.receive()
            self.assertEqual(error["error"]["code"], code)
        c.send(dict(jsonrpc="2.0", method="notifications/cancelled", params=dict(requestId=1)))
        c.send(dict(jsonrpc="2.0", method="tools/call", params=dict(name="practice_start", arguments=dict(code="V01"))))
        tools = c.rpc("tools/list")["tools"]
        self.assertEqual(len(tools), 75)
        self.assertTrue({"cad_standards", "cad_style_assess", "cad_style_preview", "cad_style_save_as"} <= {t["name"] for t in tools})
        writes = {"practice_start", "practice_submit", "practice_d01", "project_build",
                  "cad_style_save_as",
                  "design_run", "design_resume", "design_chain_build", "design_sections_save", "native_prepare", "native_open", "native_view", "native_reopen", "link_build", "link_shared", "link_solid_build", "suite_build",
                  "mining_desk_request","sync_create","sync_apply","sync_edit","sync_restore","sync_watch",
                  "sync_fork","sync_report","sync_batch","sync_open_h","sync_share_fork","sync_air_template","sync_air_fork",
                  "sync_f5_prepare","sync_f5_accept","sync_quantity_report",
                  "sync_live_edit","sync_live_controls","sync_live_undo","sync_live_publish","sync_live_solidcraft","sync_live_selection","sync_live_joint","sync_live_files"}
        for row in tools:
            self.assertFalse(row["inputSchema"]["additionalProperties"])
            self.assertEqual(row["annotations"]["readOnlyHint"], row["name"] not in writes)
            self.assertFalse(row["annotations"]["openWorldHint"])
        self.assertFalse(self.work.exists() or self.home.exists())

    def test_v_2025_06(self):
        self.pipe.hello("2025-06-18")
        self.assertEqual(self.call("practice_search", query="V01")["total"], 1)

    def test_v_2025_03(self):
        self.pipe.hello("2025-03-26")
        self.assertEqual(self.call("practice_search", query="P12")["total"], 1)
        self.pipe.send([dict(jsonrpc="2.0", id=1, method="ping"), dict(jsonrpc="2.0", method="notifications/test")])
        self.assertEqual(self.pipe.receive(), [dict(jsonrpc="2.0", id=1, result={})])

    def test_practice(self):
        self.pipe.hello()
        self.assertEqual(self.call("practice_search")["total"], 128)
        self.assertEqual(self.call("practice_search", series="D", file_only=True)["total"], 1)
        self.assertEqual(self.call("practice_progress")["items"], [])
        self.assertFalse(self.home.exists())
        a = self.call("practice_start", code="V01")
        b = self.call("practice_start", code="V01")
        self.assertTrue(a["created"] and not b["created"])
        self.assertEqual(a["round_id"], b["round_id"])
        self.assertEqual(len(a["questions"]), 3)
        self.assertEqual(set(a["questions"][0]), {"label", "unit"})
        args = dict(code="V01", round_id=a["round_id"])
        self.call("practice_submit", **args, fail=True)
        self.call("practice_submit", **args, answers=[1, 2], fail=True)
        self.call("practice_submit", **args, answers=[1, 2, True], fail=True)
        self.call("practice_submit", **args, answers=["NaN", 2, 1], fail=True)
        self.call("practice_submit", **args, submission="../成果模板.csv", fail=True)
        self.call("practice_submit", **args, submission="解答.json", fail=True)
        x = self.call("practice_submit", **args, answers=[-13, "-4", 0])
        self.assertEqual(x["status"], "待订正")
        self.assertNotIn("answer", json.dumps(x))
        self.assertNotIn("reference", json.dumps(x))
        self.assertNotIn("tolerance", json.dumps(x))
        folder = Path(a["folder"])
        self.assertTrue((folder / "复核底表.csv").is_file())
        submission = Path(a["submission_folder"]) / "测试.csv"
        shutil.copyfile(folder / "成果模板.csv", submission)
        x = self.call("practice_submit", **args, submission="测试.csv")
        self.assertFalse(x["file_ok"])
        self.assertEqual(len(list((folder / "记录").glob("*.json"))), 2)
        self.assertEqual(self.call("practice_progress", needs_review=True)["items"][0]["round_id"], a["round_id"])
        latest = sorted((folder / "记录").glob("*.json"))[-1]
        record = json.loads(latest.read_text("utf8"))
        record["evidence"].update(source=str(self.tmp / "包外.csv"), hashes={"包外.csv": "0" * 64})
        latest.write_text(json.dumps(record), "utf8")
        prior = snapshot(self.home)
        self.assertEqual(self.call("practice_progress", code="V01")["items"][0]["status"], "待复核")
        self.assertEqual(prior, snapshot(self.home))
        self.assertNotEqual(a["round_id"], self.call("practice_start", code="V01", redo=True)["round_id"])
        self.assertEqual(self.call("practice_progress", code="V01")["items"][0]["rounds"], 2)

    def test_confinement(self):
        self.pipe.hello()
        self.work.mkdir()
        outside = self.tmp / "包外.txt"
        outside.write_text("PRIVATE_SAMPLE_DO_NOT_RETURN", encoding="utf8")
        for bad in (str(outside), "../包外.txt", "..\\包外.txt", "隐藏/../文件.txt", "D:文件.txt",
                    "/根目录.txt", "\\根目录.txt", "a:流.txt", "\\\\test\\share\\文件.txt", "NUL.txt",
                    ".git/test.txt", "隧道~1/材料.txt", "密码.txt", "credentials.txt", "CONOUT$.txt",
                    "a.exe", "a.txt ", "a.txt.", "a*.txt", "https://invalid/a.txt"):
            msg = self.call("report_preflight", report=bad, fail=True)
            self.assertNotIn("PRIVATE_SAMPLE", msg)
        self.call("practice_search", reveal=True, fail=True)
        self.call("practice_start", code="V81", fail=True)
        self.call("practice_start", code="V01", redo="false", fail=True)
        self.call("practice_search", limit=True, fail=True)
        self.call("practice_start", code="P12", root=str(self.tmp), fail=True)
        self.call("practice_d01", round_id="../", fail=True)
        self.call("project_check", project="任意", grade_decimals=4, fail=True)
        self.call("mine_menu", query="剖面", menu=str(outside), fail=True)
        self.assertFalse(self.home.exists())
        self.assertEqual(list(self.work.iterdir()), [])

    def test_simulated_file_attributes(self):
        """No elevation or actual junction creation. Probe rejected metadata in-process."""
        spec = importlib.util.spec_from_file_location("mine_mcp_test", SERVER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        path = self.tmp / "属性测试.txt"
        path.write_text("ONLY A TEST", "utf8")
        before = path.lstat()
        original = Path.lstat
        for links, attrs in [(2, 0), (1, 0x400), (1, 2), (1, 4)]:
            fake = SimpleNamespace(st_mode=before.st_mode, st_size=before.st_size,
                                   st_nlink=links, st_file_attributes=attrs)
            with mock.patch.object(Path, "lstat", lambda p: fake if p == path else original(p)):
                with self.assertRaises(module.Problem):
                    module.regular(path)
        self.assertEqual(module.regular(path), path)

    def test_menu(self):
        self.pipe.hello()
        self.assertIn("THREEDMINE_HOME", self.call("mine_menu", query="画图", fail=True))
        self.pipe.menu.mkdir(parents=True)
        menu = self.pipe.menu / "menu_default.xml"
        menu.write_text('<3dmine_menu><menu_group name="画图"><menu_item name="剖面">'
                        '<Function name="internal-command"/><Visibility value="yes"/></menu_item>'
                        '<menu_item name="隐藏"><Function name="hidden"/>'
                        '<Visibility value="no"/></menu_item></menu_group></3dmine_menu>', encoding="utf8")
        found = self.call("mine_menu", query="画图 剖面")
        self.assertEqual(found["total"], 1)
        self.assertEqual(found["items"][0]["path"], "画图 → 剖面")
        self.assertNotIn("internal-command", json.dumps(found))
        self.assertEqual(self.call("mine_menu", query="画图", include_hidden=True)["total"], 2)

    def test_report(self):
        self.pipe.hello()
        self.work.mkdir()
        report = self.work / "资料.txt"
        report.write_text("仅用于地质报告核对\nPRIVATE_BODY_SAMPLE\n", encoding="utf-8")
        original = snapshot(self.work)
        args = dict(report=report.name, basic=True)
        result = self.call("report_preflight", **args)
        self.assertTrue(result["files"][0]["records"])
        self.assertNotIn("PRIVATE_BODY_SAMPLE", json.dumps(result))
        self.assertEqual(original, snapshot(self.work))
        for project in ["../外", "多/层", "C:/任意", "NUL", "x.", "3DMine运行", "3dmine原生"]:
            self.call("project_build", project=project, **args, fail=True)
        self.call("project_build", project="演示", **args, systems="../材料.json", fail=True)
        result = self.call("project_build", project="演示", **args)
        self.assertNotIn("PRIVATE_BODY_SAMPLE", json.dumps(result))
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(Path(result["index"]).is_file())
        self.assertEqual(original[report.relative_to(self.work)], snapshot(self.work)[report.relative_to(self.work)])
        before = snapshot(self.work)
        self.call("project_build", project="演示", **args, fail=True)
        checked = self.call("project_check", project="演示", expected_sha256=result["baseline_sha256"])
        self.assertTrue(checked["ok"])
        self.assertEqual(checked["status"], "blocked")
        self.assertFalse(self.call("project_check", project="演示", expected_sha256="0" * 64)["ok"])
        check = self.call("design_status", project="演示", limit=1)
        self.assertTrue(check["ok"] and not check["design_approval"])
        self.assertEqual(check["stage"],"needs_inputs")
        self.assertEqual(len(check["issues"]),1)
        self.assertFalse(self.call("native_prepare", project="演示")["ok"])
        self.call("native_open", project="演示",scene="design",fail=True)
        self.assertEqual(before, snapshot(self.work))
        (self.work / "演示/index.html").write_text("ALTERED_BODY_SAMPLE", encoding="utf-8")
        self.assertFalse(self.call("project_check", project="演示")["ok"])
        orphan = self.work / "演示/未登记文件夹"
        orphan.mkdir()
        self.call("project_check", project="演示", fail=True)

    def test_d01_and_simulated_h(self):
        self.pipe.hello()
        a = self.call("practice_start", code="D01")
        d = self.call("practice_d01", round_id=a["round_id"])
        self.assertTrue(d["teaching"])
        self.assertTrue(Path(d["index"]).is_file())
        copy = Path(a["submission_folder"]) / "同内容模拟.txt"
        shutil.copyfile(d["h_input"], copy)
        submitted = self.call("practice_submit", code="D01", round_id=a["round_id"], submission=copy.name)
        self.assertTrue(submitted["file_ok"])
        self.assertTrue(submitted["same_as_input"])
        self.assertEqual(self.call("practice_progress", code="D01")["items"][0]["status"], "文件相符")
        copy.write_bytes(copy.read_bytes() + b" ")
        self.assertEqual(self.call("practice_progress", code="D01")["items"][0]["status"], "待复核")
        self.work.mkdir()
        for name in a["materials"]:
            shutil.copyfile(Path(a["folder"]) / "材料" / name, self.work / Path(name).name)
        args = dict(report="01_青岚铜矿地质报告.docx", basis=["02_地下方案设计条件.docx"],
                    support=["教学手算对表.csv"], tables="映射.json", systems="工况.json",
                    drifts="井巷断面.json", grade="CU", basic=True)
        self.assertEqual(len(self.call("report_preflight", **args)["files"]), 6)
        report = self.call("project_build", project="教学包", **args)
        self.assertEqual(report["status"], "study")
        self.assertTrue(report["teaching"])
        sample = self.work / "教学包/成果/04_原块/质心.txt"
        self.call("project_check", project="教学包", h_export=sample.relative_to(self.work).as_posix(), fail=True)
        export = self.work / "模拟回导.txt"
        raw = sample.read_bytes()
        export.write_bytes(raw)
        req = dict(project="教学包", h_export=export.name, expected_sha256=report["baseline_sha256"])
        verified = self.call("project_check", **req)
        self.assertTrue(verified["ok"] and verified["h_verified"] and verified["same_as_input"])
        self.assertEqual(verified["h_precision"], "exact")
        self.call("project_check", **req, grade_decimals=3, fail=True)
        lines = raw.decode("gb18030").splitlines()
        rows, count = [], 0
        for line in lines[2:]:
            parts = line.split(",")
            val = Decimal(parts[10])
            rounded = val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            count += int(val != rounded)
            parts[10] = str(rounded)
            rows.append(",".join(parts))
        self.assertGreater(count, 0)
        export.write_bytes(("\r\n".join(lines[:2] + rows[::-1]) + "\r\n").encode("gb18030"))
        failed = self.call("project_check", **req)
        self.assertFalse(failed["ok"])
        self.assertIn("四位小数", failed["reason"])
        checked = self.call("project_check", **req, grade_decimals=4)
        self.assertTrue(checked["ok"] and checked["h_verified"] and not checked["same_as_input"])
        self.assertEqual(checked["h_precision"], "grade-4")
        self.assertEqual(checked["h_rounded_blocks"], count)
        export.write_bytes(("\r\n".join(lines[:2] + rows[:-1]) + "\r\n").encode("gb18030"))
        self.assertFalse(self.call("project_check", **req, grade_decimals=4)["ok"])

    def test_native_report_resume_selection_and_return(self):
        """A wrong hash or incomplete run must never start H. THREEDMINE_HOME is isolated."""
        self.pipe.hello()
        d = self.call("practice_start",code="D01")
        self.work.mkdir()
        for name in d["materials"]:
            shutil.copyfile(Path(d["folder"])/"材料"/name,self.work/Path(name).name)
        a = self.call("design_run",project="核查",report="01_青岚铜矿地质报告.docx",
                      grade="CU",basic=True,open_in_3dmine=True)
        self.assertEqual(a["stage"],"needs_inputs")
        self.assertNotIn("session",a)
        before = snapshot(self.work/"核查")
        args = dict(previous="核查",project="完整",basis=["02_地下方案设计条件.docx"],
                    support=["教学手算对表.csv"],tables="映射.json",systems="工况.json",drifts="井巷断面.json")
        self.call("design_resume",expected_sha256="e"*64,**args,fail=True)
        b = self.call("design_resume",expected_sha256=a["baseline_sha256"],**args)
        self.assertEqual(b["stage"],"native_ready")
        self.assertEqual(b["native"]["block_count"],96)
        self.assertTrue(b["teaching"] and b["requires_review"])
        self.assertEqual(snapshot(self.work/"核查"),before)
        target = self.work / "完整"
        base = self.work / "3DMine原生/完整"
        frozen = snapshot(target),snapshot(base)
        p = dict(project="完整",expected_sha256=b["baseline_sha256"],native_sha256=b["native"]["native_sha256"])
        self.assertTrue(self.call("design_status",**p)["ok"])
        self.assertTrue(self.call("native_prepare",project="完整")["reused"])
        self.assertEqual(self.call("native_inspect",scene="model",**p)["model"]["grade"],"CU")
        self.assertEqual(self.call("native_inspect",scene="design",limit=1,**p)["next_offset"],1)
        for bad in (dict(scene="design",layers=["missing"]),dict(scene="model",material=[1,1]),
                    dict(scene="design",coordinate=12),dict(scene="model",min_z=9e9),
                    dict(scene="overview",min_grade=1),dict(scene="model",direction="plan")):
            self.call("native_view",**p,**bad,fail=True)
        self.assertFalse((self.work/"3DMine运行").exists())
        # A workstation without the supported build retains a verifiable copy.
        self.assertFalse(self.call("native_status")["launch_available"])
        failed = self.call("native_open",scene="design",**p)
        self.assertTrue(failed["launch_failed"] and not failed["app_started"])
        self.assertFalse(failed["ok"] or failed["import_verified"])
        receipt = self.call("native_status",run_id=failed["run_id"])
        self.assertTrue(receipt["copy_unchanged"] and receipt["recorded"])
        self.assertFalse(receipt["app_started"] or receipt["active_view_verified"])
        for params in (dict(scene="model",min_z=1117.5,material=1),
                       dict(scene="block_surface",min_z=1117.5,material=[1]),
                       dict(scene="design",section_axis="x",coordinate=500020),
                       dict(scene="overview",direction="front")):
            scene=params["scene"]
            r=self.call("native_view",**p,**params)
            self.assertFalse(r["app_started"] or r["import_verified"])
            self.assertEqual(r["teaching"],True)
            rid=r["run_id"]
            st=self.call("native_status",run_id=rid)
            self.assertTrue(st["recorded"] and st["copy_unchanged"] and not st["app_started"])
            if scene in ("model","block_surface"):
                self.assertEqual(r["details"]["count"],16)
            if scene=="block_surface":
                self.assertEqual(r["details"]["exposed_quads"]*2,r["details"]["faces"])
            if scene=="design":
                self.assertEqual(r["direction"],"side")
            path=Path(r["copy_path"])
            rel=path.relative_to(self.work).as_posix()
            field="block_model" if scene=="model" else "saved_project"
            same=self.call("native_compare",scene=scene,run_id=rid,**p,**{field:rel})
            self.assertTrue(same["ok"] and same["same_as_generated"] and not same["provenance_verified"])
            self.call("native_reopen",scene=scene,run_id=rid,returned=rel,return_sha256="d"*64,**p,fail=True)
            if scene!="overview":
                self.assertFalse(self.call("native_compare",scene=scene,**p,**{field:rel})["ok"])
            path.write_bytes(path.read_bytes()[:-1])
            self.assertFalse(self.call("native_status",run_id=rid)["copy_unchanged"])
            self.assertFalse(self.call("native_compare",scene=scene,run_id=rid,**p,**{field:rel})["ok"])
        self.assertEqual(frozen,(snapshot(target),snapshot(base)))
        (base/"overview"/"geometry.3dp").write_bytes(b"broken")
        self.assertFalse(self.call("native_check",**p)["ok"])
        self.assertFalse(self.call("design_status",**p)["ok"])
        self.call("native_open",scene="overview",**p,fail=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
