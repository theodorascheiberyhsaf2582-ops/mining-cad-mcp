"""Check the editable case against the viewer and both MCP entry points, offline."""
import base64
from copy import deepcopy
import gzip
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control", "hintcad-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import mine_link as L
import mine_mcp as rpc
import sync_model as M
import sync_scenarios as C
import sync_store as S


class BuiltInModels(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.work = base / "独立联用"
        vent = L.mod("vent_bridge")
        for stub in (patch.object(vent, "template", side_effect=vent.VError("offline")),
                     patch.object(L.mod("drift_solid"), "_engine", return_value=(None, "offline"))):
            stub.start()
            self.addCleanup(stub.stop)
        self.servers = {}
        for service in ("mine3d", "mining-cad"):
            server = rpc.Server(self.work, base / "练习", service=service)
            self.servers[service] = server
            self.addCleanup(lambda s=server: s.desk and s.desk.close())
            server.request(dict(jsonrpc="2.0", id=1, method="initialize", params=dict(
                protocolVersion="2025-11-25", capabilities={},
                clientInfo=dict(name="test-case", version="1"))))
            server.request(dict(jsonrpc="2.0", method="notifications/initialized"))

    def call(self, tool, success=True, service="mining-cad", **kw):
        r = self.servers[service].call(tool, kw)
        self.assertEqual(not r["isError"], success, r["content"][0]["text"][:200])
        if success:
            return r["structuredContent"]

    def test_all_viewer_axes_are_the_same_geometry(self):
        packed = json.loads((ROOT / "skills/mining-cad/scripts/yunxiu/scene.json").read_bytes())
        raw = gzip.decompress(base64.b64decode(packed["glb"], validate=True))
        doc = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
        items = {n["extras"]["axis"]: n["extras"] for n in doc["nodes"] if "axis" in n["extras"]}
        self.assertEqual(set(items), set(range(1, 239)))
        for name, sizes in (("yunxiu_physical", (201, 238)), ("yunxiu_air", (170, 199))):
            data = M.training(name)
            spec = data["spec"]
            xyz = {p["id"]: [p[k] for k in "xyz"] for p in spec["nodes"]}
            rows = {r["id"]: r for r in spec["airways"]}
            self.assertEqual((len(xyz), len(rows)), sizes)
            if name == "yunxiu_air":
                self.assertEqual(set(rows) - set(items), {239, 240, 241})
                self.assertEqual(set(items) & set(rows), {i for i, r in items.items() if r["q"] is not None})
            for number in set(rows) & set(items):
                ref, row = items[number], rows[number]
                self.assertEqual(ref["nodes"], [row["from"], row["to"]])
                for field, node in (("a", "from"), ("b", "to")):
                    for x, y in zip(ref[field], xyz[row[node]]):
                        self.assertAlmostEqual(x, y, places=5, msg=str(number))
                for key in ("width", "height", "k"):
                    self.assertAlmostEqual(ref[key], row[key], places=7, msg=str(number))

    def test_sources_are_pinned_and_mutually_exclusive(self):
        source = M.training("yunxiu_air")
        for field in ("name", "pin", "placement", "spec", "source"):
            bad = deepcopy(source)
            bad[field] = None
            with self.assertRaises(L.LinkError):
                M.check_training("yunxiu_air", bad)
        for opt in (dict(example="../x"), dict(example=True), dict(example="yunxiu"),
                    dict(example="yunxiu_air", demo=True), dict(example="yunxiu_air", batch="工程"),
                    dict(example="yunxiu_air", expected_sha256="0"*64)):
            self.call("sync_create", False, session="不能建", **opt)
        self.assertEqual(S.catalog(self.work), [])

    def test_read_only_launch_does_not_create_and_checks_ids(self):
        for service in self.servers:
            data = self.call("open_mining_desk", service=service, example="yunxiu", airway_id=238)
            self.assertTrue(data["read_only"])
            self.assertEqual(data["airway_id"], 238)
            for item in (dict(example="yunxiu", airway_id=239), dict(example="yunxiu", airway_id=0),
                         dict(example="yunxiu", airway_id=True), dict(airway_id=88),
                         dict(session="无此会话", example="yunxiu", airway_id=88)):
                self.call("open_mining_desk", False, service=service, **item)
        self.assertEqual(S.catalog(self.work), [])

    def test_no_match_by_name_and_no_overwriting(self):
        decoy = S.create(self.work, "云岫-通风教学", demo=True)
        self.assertNotIn("example", decoy)
        self.call("sync_create", False, session=decoy["session"], example="yunxiu_air")
        self.assertEqual(S.catalog(self.work)[0]["revision"], decoy["revision"])
        self.assertNotIn("example", S.catalog(self.work)[0])
        made = self.call("sync_create", service="mine3d", session="另存几何", example="yunxiu_physical")
        self.assertEqual(made["example"], "yunxiu_physical")
        self.assertNotIn("model", made)
        row = self.call("sync_status", session=made["session"], airway_id=238)
        self.assertEqual(row["segment"]["end_node"], "WP2")
        self.call("open_mining_desk", False, session=made["session"], airway_id=239)
        self.assertTrue(S.audit(self.work, made["session"])["ok"])

    def test_current_historical_and_forked_models(self):
        name = "带中文的通风副本"
        new = self.call("sync_create", session=name, example="yunxiu_air")
        self.assertNotIn("model", new)
        self.assertEqual(new["example"], "yunxiu_air")
        for extra in (dict(include=True), dict(audit=True), dict(revision_no=2)):
            self.call("sync_status", False, session=name, airway_id=88, **extra)
        self.call("sync_status", False, session=name, airway_id=238)
        self.call("sync_status", False, airway_id=88)
        self.assertEqual(self.call("open_mining_desk", session=name, airway_id=88)["airway_id"], 88)
        self.assertEqual(self.call("sync_status", session=name, airway_id=239)["segment"]["fixed_flow_m3s"], 94)
        edit = dict(session=name, revision=new["revision"], airway_id=88, field="start_m", value=[-231, 40, 840])
        self.call("sync_edit", **edit)
        self.call("sync_edit", False, **edit)
        for extra, length in (({}, 44), (dict(revision_no=1), 48), (dict(revision_no=2), 44)):
            row = self.call("sync_status", session=name, airway_id=88, **extra)
            self.assertNotIn("model", row)
            self.assertEqual(row["scope"], "published_revision")
            self.assertFalse(row["native_solver_verified"] or row["production_approval"])
            self.assertEqual(row["connected"], {"T21": [84, 85], "J2": [83, 89]})
            self.assertEqual(row["segment"]["length_m"], length)
            self.assertIsNone(row["segment"]["saved_m3s"])
        copy = C.fork(self.work, name, row["revision"], "历史另建", from_no=1)
        self.assertEqual(copy["example"], "yunxiu_air")
        self.assertEqual(self.call("sync_status", session="历史另建", airway_id=88)["segment"]["length_m"], 48)
        for session in (name, "历史另建"):
            self.assertTrue(S.audit(self.work, session)["ok"])

    def test_live_entry_is_pinned_and_read_only_in_both_services(self):
        for key, selected in (("yunxiu_air", 88), ("yunxiu_physical", 238)):
            name = "实时联用" + key
            made = self.call("sync_create", session=name, example=key)
            root = Path(made["working"]).parent
            files = S.tree(root / S.WORK)
            for service in self.servers:
                with self.subTest(service=service, example=key):
                    ref = dict(session=name, follow_revision=made["revision"])
                    for extra in ({}, {"airway_id": selected}):
                        page = self.call("open_mining_desk", service=service, **ref, **extra)
                        self.assertTrue(page["read_only"] and page["teaching"])
                        self.assertEqual(page["version_no"], 1)
                        self.assertEqual(page["airway_id"], extra.get("airway_id", 88))
                        self.assertEqual(page["source_sha256"], made["source_sha256"])
                        self.assertEqual(page["follow_revision"], made["revision"])
                        self.assertNotIn("model", page)
                    for bad in ({"example": "yunxiu"}, {"project": "禁止混用"}, {"road": "禁止混用"},
                                {"airway_id": 239}, {"airway_id": True}, {"follow_revision": "f" * 64}):
                        self.call("open_mining_desk", False, service, **{**ref, **bad})
                    if key == "yunxiu_air":
                        self.call("open_mining_desk", False, service, **ref, airway_id=238)
                    self.assertFalse(self.servers[service].desk.watch.selected)
            self.assertEqual(S.tree(root / S.WORK), files)
            self.assertEqual(S.audit(self.work, name)["checked"], 1)

    def test_west_preset_is_independent_and_reproducible(self):
        base = M.training("yunxiu_air")
        name = "西翼调坡加宽风网"
        made = self.call("sync_create", session=name, example="yunxiu_west")
        self.assertEqual(made["source_sha256"], base["pin"])
        self.assertEqual(made["example"], "yunxiu_air")
        root = Path(made["working"]).parent
        _, doc = S.version(root, S._record(root))
        self.assertEqual(M.diff(base["spec"], doc["spec"]), {
            "node:T21": [-231, 40, 841.635], "node:J2": [-187, 40, 842.295], "edge:88:width": 5.6})
        self.assertEqual(len(doc["segments"]), 199)
        self.assertEqual(doc["flow_source"], "independent")
        self.assertTrue(all(r["saved_m3s"] is None for r in doc["segments"]))
        row = next(r for r in doc["segments"] if r["airway_id"] == 88)
        self.assertAlmostEqual(row["independent_m3s"], -1.9450309631, places=6)
        self.assertEqual(self.call("open_mining_desk", session=name, follow_revision=made["revision"])["airway_id"], 88)
        self.call("sync_create", False, session=name, example="yunxiu_west")
        self.assertEqual(S.audit(self.work, name)["checked"], 1)
        self.assertEqual(M.training("yunxiu_air"), base)

    def test_live_entry_refuses_stale_or_unpublished_work(self):
        name = "西翼测试"
        made = self.call("sync_create", session=name, example="yunxiu_air")
        args = dict(session=name, follow_revision=made["revision"])
        self.call("open_mining_desk", False, follow_revision=made["revision"])
        self.call("sync_edit", session=name, revision=made["revision"], airway_id=88,
                  field="start_m", value=[-231, 40, 840])
        self.call("open_mining_desk", False, **args)
        args["follow_revision"] = S.status(self.work, name)["revision"]
        self.assertEqual(self.call("open_mining_desk", **args)["version_no"], 2)
        axis = Path(made["working"]) / "geometry.3ds"
        axis.write_bytes(axis.read_bytes() + b"*")
        self.call("open_mining_desk", False, **args)
        self.assertTrue(axis.read_bytes().endswith(b"*"))
        other = S.create(self.work, "云岫-通风教学", demo=True)
        self.call("open_mining_desk", False, session=other["session"], follow_revision=other["revision"])

    def test_file_only_first_edition_creates_its_own_journal(self):
        name = "解压首版"
        made = self.call("sync_create", session=name, example="yunxiu_physical")
        journal = Path(made["working"]).parent / S.TX
        journal.rmdir()  # Simulate a ZIP or copy that only contains ordinary files.
        self.call("open_mining_desk", session=name, follow_revision=made["revision"])
        self.assertFalse(journal.exists())
        self.call("sync_edit", session=name, revision=made["revision"], airway_id=53,
                  field="end_m", value=[444, 350, 1071.25])
        self.assertEqual(len(list(journal.glob("*/完成.json"))), 1)
        self.assertTrue(S.audit(self.work, name)["clean"])
        self.assertEqual(S.audit(self.work, name)["checked"], 2)

    def test_live_entry_never_replaces_a_conflicting_journal_path(self):
        name = "目录冲突"
        made = self.call("sync_create", session=name, example="yunxiu_air")
        folder = Path(made["working"])
        journal = folder.parent / S.TX
        journal.rmdir()
        journal.write_bytes(b"keep")
        inputs = S.tree(folder)
        self.call("sync_edit", False, session=name, revision=made["revision"], airway_id=88,
                  field="start_m", value=[-231, 40, 840])
        self.assertEqual(journal.read_bytes(), b"keep")
        self.assertEqual(S.tree(folder), inputs)
        self.assertEqual(S.audit(self.work, name)["revision"], made["revision"])

    def test_pending_changes_are_distinct_from_published_values(self):
        name = "独立检验"
        made = self.call("sync_create", session=name, example="yunxiu_air")
        folder = Path(made["working"])
        axis = folder / "geometry.3ds"
        self.assertTrue(axis.is_file())
        axis.write_bytes(axis.read_bytes() + b"*")
        row = self.call("sync_status", session=name, airway_id=88)
        self.assertTrue(row["pending"])
        self.assertEqual(row["state"], "pending")
        self.assertEqual(row["segment"]["length_m"], 48)
        self.assertTrue(axis.read_bytes().endswith(b"*"))
        source = folder.parent / S.SEED / "basis.json"
        source.write_bytes(source.read_bytes() + b" ")
        self.call("sync_status", False, session=name, airway_id=88)
        self.call("open_mining_desk", False, session=name, airway_id=88)
