"""Cross-session geometry on sealed, synthetic inputs. No native applications are needed."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control", "hintcad-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import desk_api
import mine_link as L
import mine_mcp
import sync_geometry as G
import sync_model as M
import sync_scenarios as C
import sync_store as S


def edit(i, field, value):
    return dict(airway_id=i, field=field, value=value)


def snapshot(root):
    return {p.relative_to(root): (hashlib.sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


def arguments(a, b):
    return dict(session=a["session"], revision=a["revision"],
                target_session=b["session"], target_revision=b["revision"])


class Transfer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.work = self.root / "联用"
        vent = L.mod("vent_bridge")
        for stub in (patch.object(vent, "template", side_effect=vent.VError("offline")),
                     patch.object(L.mod("drift_solid"), "_engine", return_value=(None, "offline"))):
            stub.start()
            self.addCleanup(stub.stop)
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)

    def new(self, name, changes=(), key=None):
        kw = dict(example=key) if key else dict(demo=True)
        s = S.create(self.work, name, **kw)
        return self.change(s, list(changes)) if changes else s

    def change(self, s, changes):
        r = C.preview(self.work, s["session"], s["revision"], changes)
        return S.apply(self.work, s["session"], s["revision"], mode="edit", changes=changes,
                       preview_sha256=r["preview_sha256"])

    def publish(self, args, preview, **opts):
        return self.desk.request("share_fork", dict(args, new_session="新方案",
                                 preview_sha256=preview["preview_sha256"], **opts))

    def test_transfer_forks_geometry_with_receivers_conditions_and_trace(self):
        a = self.new("通风", [edit(3, "end_m", [9, 24, 111]), edit(3, "k_kg_m3", .08)])
        b = self.new("开拓", [edit(3, "width_m", 4.3), edit(3, "k_kg_m3", .014)])
        args = arguments(a, b)
        before = snapshot(self.work)
        with patch.object(M, "make", side_effect=AssertionError("preview created files")):
            plan = self.desk.request("share_preview", args)
            self.assertEqual(plan, G.preview(self.work, **args))
        self.assertEqual(snapshot(self.work), before)
        self.assertEqual(plan["adopted"], ["node:D"])
        self.assertEqual(plan["geometry_ids"], [3, 4, 11])
        self.assertEqual(plan["retained_friction"], [3])
        self.assertEqual(plan["state"], "ready")
        self.assertEqual(plan["shared_axes"], 12)
        self.assertFalse(plan["production_approval"] or plan["native_solver_verified"])
        out = self.publish(args, plan)
        self.assertEqual(out["no"], 1)
        src = out["history"][0]["forked_from"]
        self.assertEqual((src["revision"], src["shared_geometry"]["source"]["revision"]),
                         (b["revision"], a["revision"]))
        self.assertEqual(src["shared_geometry"]["preview_sha256"], plan["preview_sha256"])
        self.assertEqual(out["flow_source"], "independent")
        r = out["model"]["segments"][2]
        self.assertEqual((r["end_m"], r["width_m"], r["k_kg_m3"]), ([9, 24, 111], 4.3, .014))
        self.assertTrue(all(row["saved_m3s"] is None for row in out["model"]["segments"]))
        self.assertTrue(S.audit(self.work, "新方案")["clean"])
        after = snapshot(self.work)
        self.assertEqual(before, {k: after[k] for k in before})
        self.assertEqual(G.preview(self.work, **arguments(a, out))["state"], "unchanged")

    def test_both_axes_and_cross_sections_are_atomic_conflicts(self):
        a = self.new("A", [edit(3, "end_m", [9, 24, 111]), edit(3, "width_m", 5)])
        b = self.new("B", [edit(3, "end_m", [8, 25, 111]), edit(3, "height_m", 3.6)])
        args = arguments(a, b)
        blocked = G.preview(self.work, **args)
        self.assertEqual(blocked["state"], "conflict")
        self.assertEqual(blocked["unresolved"], ["node:D", "section:3"])
        self.assertIsNone(blocked["preview_sha256"])
        with self.assertRaises(L.LinkError):
            self.publish(args, blocked)
        x = dict(key="node:D", use="source")
        y = dict(key="section:3", use="target")
        self.assertEqual(G.preview(self.work, **args, decisions=[y])["unresolved"], ["node:D"])
        for bad in [[x, x], [dict(key="section:7", use="source")], [dict(x, use="mix")], ["node:D"], {}]:
            with self.assertRaises(L.LinkError):
                G.preview(self.work, **args, decisions=bad)
        r = G.preview(self.work, **args, decisions=[x, y])
        self.assertEqual(r, G.preview(self.work, **args, decisions=[y, x]))
        with self.assertRaises(L.LinkError):
            self.publish(args, r, decisions=[x, dict(y, use="source")])
        out = self.publish(args, r, decisions=[x, y])
        row = out["model"]["segments"][2]
        self.assertEqual((row["end_m"], row["width_m"], row["height_m"]), ([9, 24, 111], 4, 3.6))

    def test_unchanged_and_target_only_do_not_restore_the_source_or_duplicate(self):
        a = self.new("A")
        b = self.new("B", [edit(2, "width_m", 5)])
        args = arguments(a, b)
        keep = G.preview(self.work, **args)
        self.assertEqual((keep["state"], keep["adopted"]), ("unchanged", []))
        self.assertEqual(keep["fields"][0]["use"], "target")
        with self.assertRaises(L.LinkError):
            self.publish(args, keep)
        with self.assertRaises(L.LinkError):
            G.preview(self.work, **arguments(a, a))
        with self.assertRaises(L.LinkError):
            self.desk.request("share_preview", dict(args, arbitrary_path="C:/dest"))
        self.assertEqual(G.preview(self.work, **arguments(b, a))["adopted"], ["section:2"])

    def test_changed_inputs_or_bad_receipts_stop_a_fork(self):
        a = self.new("A", [edit(2, "width_m", 5)])
        b = self.new("B")
        args = arguments(a, b)
        r = G.preview(self.work, **args)
        for kw in [dict(args, revision="b"*64), dict(args, target_revision="c"*64)]:
            with self.assertRaises(L.LinkError):
                self.publish(kw, r)
        with self.assertRaises(L.LinkError):
            self.publish(args, dict(r, preview_sha256="a"*64))
        for state in (a, b):
            with self.assertRaises(L.LinkError):
                G.fork(self.work, **args, new_session=state["session"], preview_sha256=r["preview_sha256"])
            path = Path(state["working"]) / state["inputs"]["strings"]
            data = path.read_bytes()
            path.write_bytes(data+b"pending")
            with self.assertRaises(L.LinkError):
                self.publish(args, r)
            path.write_bytes(data)
        self.change(a, [edit(2, "height_m", 6)])
        with self.assertRaises(L.LinkError):
            self.publish(args, r)
        self.assertFalse((self.work / S.ROOT / "新方案").exists())

    def test_mid_build_save_or_corrupt_version_on_either_side_never_publishes(self):
        a = self.new("A", [edit(2, "width_m", 5)])
        b = self.new("B")
        args = arguments(a, b)
        r = G.preview(self.work, **args)
        make = M.make
        for state in (a, b):
            for path in (Path(state["working"]) / state["inputs"]["strings"], Path(state["folder"]) / "model.json"):
                data = path.read_bytes()
                def interrupt(*pos, **kw):
                    doc = make(*pos, **kw)
                    path.write_bytes(data+b"changed")
                    return doc
                with patch.object(M, "make", interrupt), self.assertRaises(L.LinkError):
                    self.publish(args, r)
                self.assertEqual(path.read_bytes(), data+b"changed")
                path.write_bytes(data)
                self.assertFalse((self.work / S.ROOT / "新方案").exists())
        self.assertTrue(S.audit(self.work, "A")["clean"] and S.audit(self.work, "B")["clean"])

    def test_mismatched_origins_do_not_pair_even_when_ids_match(self):
        a = M.example()
        for field, value in (("name", "同名替代"), ("pin", "1"*64), ("teaching", False)):
            with self.assertRaises(L.LinkError):
                G._aligned(a, dict(a, **{field: value}))
        b = deepcopy(a)
        b["spec"]["airways"][0]["to"] = "C"
        with self.assertRaises(L.LinkError):
            G._aligned(a, b)
        t, p = M.training("yunxiu_air"), M.training("yunxiu_physical")
        axes, nodes, left, right = G._aligned(t, p)
        self.assertEqual((len(axes), len(nodes), len(right), left), (196, 169, 42, [239, 240, 241]))
        t["placement"]["z_datum"] = "另一高程"
        with self.assertRaises(L.LinkError):
            G._aligned(t, p)

    def test_paired_projection_in_both_directions_and_boundary_linkage(self):
        air = self.new("风路", [edit(88, "start_m", [-231, 40, 840])], "yunxiu_air")
        physical = self.new("实体", key="yunxiu_physical")
        args = arguments(air, physical)
        r = G.preview(self.work, **args)
        self.assertEqual(r["geometry_ids"], [84, 85, 88])
        self.assertEqual(r["source_only"], [239, 240, 241])
        self.assertFalse(r["linked_target_only"])
        out = self.publish(args, r)
        self.assertEqual(out["example"], "yunxiu_physical")
        self.assertEqual(out["flow_source"], "none")
        self.assertEqual(len(out["model"]["segments"]), 238)
        self.assertEqual(out["model"]["segments"][87]["length_m"], 44)
        out = self.change(out, [edit(88, "width_m", 5.6), edit(88, "k_kg_m3", .016),
                                edit(1, "start_m", [-341, -80, 1002.55])])
        back = arguments(out, air)
        r = G.preview(self.work, **back)
        self.assertEqual(r["retained_friction"], [88])
        self.assertEqual(r["linked_target_only"], [241])
        self.assertEqual(r["geometry_ids"], [1, 88, 241])
        result = G.fork(self.work, **back, new_session="返风网", preview_sha256=r["preview_sha256"])
        index = {row["airway_id"]: row for row in result["model"]["segments"]}
        self.assertEqual((len(index), index[88]["width_m"], index[88]["k_kg_m3"]), (199, 5.6, .014))
        self.assertEqual(index[239]["fixed_flow_m3s"], 94)
        self.assertEqual(result["flow_source"], "independent")
        self.assertEqual(index[1]["start_m"], index[241]["end_m"])

    def test_shared_mcp_page_and_preview_guard(self):
        a = self.new("A", [edit(3, "width_m", 5), edit(4, "width_m", 6)])
        b = self.new("B")
        server = mine_mcp.Server(self.work, self.root / "练习", service="mine3d")
        self.addCleanup(lambda: server.desk and server.desk.close())
        args = arguments(a, b)
        def call(name, success=True, **kw):
            data = server.call(name, dict(args, **kw))
            self.assertEqual(not data["isError"], success, str(data)[:240])
            if success:
                return data["structuredContent"]
        first = call("sync_share_preview", limit=1)
        second = call("sync_share_preview", offset=first["next_offset"])
        self.assertEqual(first["field_count"], 2)
        self.assertNotEqual(first["fields"], second["fields"])
        self.assertEqual(first["preview_sha256"], second["preview_sha256"])
        self.assertNotIn("comparison", first)
        call("sync_share_preview", False, offset=2)
        call("sync_share_preview", False, decisions=[dict(key="section:3", use="both")])
        call("sync_share_fork", False, new_session="新方案")
        out = call("sync_share_fork", new_session="新方案", preview_sha256=first["preview_sha256"])
        self.assertEqual(out["session"], "新方案")
        self.assertNotIn("model", out)
        self.assertTrue(S.audit(self.work, "新方案")["clean"])


if __name__ == "__main__":
    unittest.main()
