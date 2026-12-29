"""Offline CAD moves on a synthetic report. No pre-existing projects or native apps."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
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
import desk_linxi
import mine_link as L
import report_chain
import sync_store as S


def ref(state):
    return dict(session=state["session"], revision=state["revision"])


def snapshot(root, exclude=None):
    return {p.relative_to(root): (sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns)
            if p.is_file() else None for p in root.rglob("*")
            if exclude is None or not p.is_relative_to(exclude)}


def move(row, delta):
    return [dict(airway_id=row["airway_id"], field=field, value=[x+d for x, d in zip(row[field], delta)])
            for field in ("start_m", "end_m")]


class ReportLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        local = {k: str(root) for k in ("LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "TMPDIR")}
        cls.enterClassContext(patch.dict(os.environ, local))
        cls.enterClassContext(patch.object(tempfile, "tempdir", str(root)))
        vent = L.mod("vent_bridge")
        cls.enterClassContext(patch.object(vent, "template", side_effect=vent.VError("offline")))
        cls.enterClassContext(patch.object(L.mod("drift_solid"), "_engine", return_value=(None, "offline")))

        # Give one branch a real arch outline, distinct from its equivalent ventilation rectangle.
        cls.fixture = work = root / "fixture"
        sample = desk_linxi.create(work)
        drifts = L.data(work / sample["drifts"])
        drifts["profiles"].append(dict(id="ARCH", shape="three_center", width=4., spring_height=2.,
                                       rise=1., side_radius=.4, segments_per_arc=6, source="虚拟教学断面"))
        next(r for r in drifts["routes"] if r["id"] == "D2")["profile"] = "ARCH"
        L.save(work / "arch.json", drifts)
        L.save(work / "vent.json", dict(L.data(work / sample["vent_settings"]), section_policy="area_resistance"))
        args = dict(project="教学矿区", report=sample["combined"], combined=True, drifts="arch.json",
                    systems=sample["systems"], vent_settings="vent.json", batch="教学批次")
        plan = report_chain.preview(work, **args)
        result = report_chain.build(work, dict(args, input_sha256=plan["input_sha256"]))
        # The report wizard offers automatic session creation only with a native VSM template.
        S.create(work, "原版", batch=args["batch"], expected_sha256=result["linked"]["sha256"])

    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=self.fixture.parent))
        self.work = shutil.copytree(self.fixture, Path(tmp) / "mine")
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)
        self.call = self.desk.request
        self.source = self.call("state", dict(session="原版", verify=True))
        self.rows = self.source["model"]["segments"]
        self.arch = next(s for s in self.rows if s["route"] == "D2")
        self.delta = [.5, .25, .125]
        self.changes = move(self.arch, self.delta)
        self.args = dict(ref(self.source), layout=True, changes=self.changes)
        self.origin = dict(ref(self.source), no=self.source["no"], source_sha256=self.source["source_sha256"])

    def fork_args(self, plan):
        return dict(self.args, new_session="改线", reason="教学平移", preview_sha256=plan["preview_sha256"])

    def assertUnchanged(self, before, exclude=None):
        after = snapshot(self.work, exclude)
        self.assertSetEqual(set(before), set(after))
        self.assertEqual([p for p in before if before[p] != after[p]], [])


    def test_desk_releases_orientation_only_and_keeps_the_sealed_model_intact(self):
        data = self.source["model"]
        raw = S.status(self.work, "原版", verify=True)["model"]
        self.assertNotIn("section_up", raw)
        self.assertEqual(set(data) - set(raw), {"section_up"})
        self.assertEqual(set(data["section_up"]), {str(row["airway_id"]) for row in self.rows})
        self.assertTrue(all(len(vec) == 3 and math.hypot(*vec) for vec in data["section_up"].values()))
        self.assertEqual(raw, {k: v for k, v in data.items() if k != "section_up"})
        with patch.object(S, "source", side_effect=OSError("source not available")):
            result = dict(self.source, model=raw)
            desk_api.viewport_frames(self.work, result)
        self.assertIn("section_warning", result["model"])
        self.assertNotIn("section_warning", raw)
        self.assertNotIn("section_up", result["model"])

    def test_per_shaft_up_takes_precedence_and_returned_vectors_are_copies(self):
        default = [0, 0, 1]
        shaft = [0, 1, 0]
        source = dict(kind="network", placement=dict(up=default, up_by_id={"4": shaft}))
        directions = desk_api.section_directions(source, [dict(airway_id=n) for n in (1, 4)])
        self.assertEqual(directions, {"1": default, "4": shaft})
        directions["4"][0] = 1
        self.assertEqual(shaft, [0, 1, 0])
        for vector in ([0, 0, 0], [1, 2], [0, 1, math.inf], [False, 1, 0]):
            source["placement"]["up"] = vector
            with self.assertRaises(L.LinkError):
                desk_api.section_directions(source, [dict(airway_id=1)])

    def test_translation_moves_all_incident_axes_and_rebuilds_native_copies(self):
        before = snapshot(self.work)
        plan = self.call("plan", self.args)
        self.assertUnchanged(before)
        self.assertTrue(plan["layout"])
        self.assertEqual(plan["summary"]["geometry"], 3)
        self.assertGreaterEqual(plan["summary"]["joints"], 3)
        still = next(row for row in plan["changes"] if "joints" in row["groups"] and not row["moved_m"])
        self.assertEqual(still["before_axis"], still["after_axis"])
        self.assertEqual(still["fields"]["end_cut_normal"]["before"], [0., 0., -1.])
        self.assertGreater(math.hypot(*still["fields"]["end_cut_normal"]["delta"]), 1.e-4)
        self.assertAlmostEqual(plan["summary"]["max_move_m"], math.hypot(*self.delta))
        saved = self.call("fork", self.fork_args(plan))
        state = self.call("state", dict(session=saved["session"], verify=True))
        self.assertEqual((state["no"], state["state"], state["model"]["source_kind"]), (1, "clean", "layout_study"))
        self.assertEqual(state["model"]["layout_origin"], self.origin)
        self.assertEqual(state["history"][0]["forked_from"], dict(ref(self.source), no=self.source["no"]))
        self.assertNotEqual(state["model"]["generation"], self.source["model"]["generation"])
        self.assertNotEqual(state["source_sha256"], self.source["source_sha256"])
        self.assertFalse(state["production_approval"])
        self.assertFalse(state["native_solver_verified"])
        self.assertTrue(self.arch["equivalent"])
        self.assertEqual(self.arch["shape"], "three_center")

        moved = {self.arch["start_node"]: self.changes[0]["value"], self.arch["end_node"]: self.changes[1]["value"]}
        actual = {s["airway_id"]: s for s in state["model"]["segments"]}
        for old in self.rows:
            row = actual[old["airway_id"]]
            for key in ("start_node", "end_node", "route", "segment", "shape", "section_xy_mm",
                        "mesh_area_m2", "width_m", "height_m", "k_kg_m3"):
                self.assertEqual(row[key], old[key], key)
            for side in ("start", "end"):
                self.assertEqual(row[side+"_m"], moved.get(old[side+"_node"], old[side+"_m"]))
            self.assertAlmostEqual(row["length_m"], math.dist(row["start_m"], row["end_m"]))
            self.assertLess(row["mine_error_m"], 1e-6)
            self.assertIsNone(row["saved_m3s"])

        for tag in ("3dmine", "strings"):
            working = Path(state["working"]) / state["inputs"][tag]
            sealed = Path(state["folder"]) / state["model"]["files"][tag]
            self.assertEqual(L.sha(working), L.sha(sealed))
            self.assertNotEqual(L.sha(working), L.sha(Path(self.source["working"]) / self.source["inputs"][tag]))
        comparison = self.call("compare", dict(ref(self.source), other_session=state["session"],
                                               other_revision=state["revision"]))
        for metric in ("length_m", "prism_m3", "gross_m3", "union_m3"):
            self.assertAlmostEqual(comparison["summary"][metric]["after"], plan["summary"][metric]["after"], places=5)
        self.assertUnchanged(before, exclude=Path(state["working"]).parent)

    def test_edit_restore_and_historical_fork_keep_the_original_report(self):
        first = self.call("fork", self.fork_args(self.call("plan", self.args)))
        row = next(s for s in first["model"]["segments"] if s["route"] == "D2")
        edit = dict(ref(first), changes=move(row, [0., .25, 0.])[1:])
        plan = self.call("plan", edit)
        request = dict(edit, mode="edit", preview_sha256=plan["preview_sha256"])
        second = self.call("apply", request)
        self.assertNotEqual(first["model"]["geometry_sha256"], second["model"]["geometry_sha256"])
        before = snapshot(self.work)
        with self.assertRaises(ValueError):
            self.call("apply", request)
        self.assertUnchanged(before)
        restored = self.call("apply", dict(ref(second), mode="restore", revision_no=1))
        child = self.call("fork", dict(ref(restored), new_session="取第二版", from_no=2))
        self.assertEqual(restored["model"]["geometry_sha256"], first["model"]["geometry_sha256"])
        self.assertEqual(child["model"]["geometry_sha256"], second["model"]["geometry_sha256"])
        self.assertEqual(child["history"][0]["forked_from"], dict(ref(second), no=2))
        for state in (second, restored, child):
            self.assertEqual(state["model"]["layout_origin"], self.origin)
            self.assertEqual(state["source_sha256"], first["source_sha256"])
        home = self.call("home", {})
        project = next(p for p in home["projects"] if self.source["session"] in p["sessions"])
        for state in (restored, child):
            self.assertIn(state["session"], project["sessions"])
            audit = self.call("audit", ref(state))
            self.assertTrue(audit["clean"])
            self.assertEqual(audit["checked"], state["no"])

    def test_invalid_moves_and_direct_apply_leave_source_untouched(self):
        before = snapshot(self.work)
        start, end = self.changes
        neighbor = next(s for s in self.rows if s["end_node"] == self.arch["start_node"])
        conflict = dict(airway_id=neighbor["airway_id"], field="end_m", value=neighbor["end_m"])
        other = next(s for s in self.rows if s["route"] == "D3")
        crossing = [(x+y)/2 for x, y in zip(other["start_m"], other["end_m"])]
        for changes in ([start, conflict], [dict(end, value=self.arch["start_m"])], [dict(end, value=crossing)],
                        [dict(start, value=[0., 1., math.nan])], [dict(end, field="k_kg_m3", value=.02)],
                        [dict(start, value=self.arch["start_m"])]):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.call("plan", dict(self.args, changes=changes))
        with self.assertRaises(ValueError):
            self.call("plan", dict(ref(self.source), changes=self.changes))
        # An ordinary edit may lengthen this free end. A layout request must always fork.
        terminal = move(self.arch, [1., 0., 0.])[1:]
        with self.assertRaises(ValueError):
            self.call("apply", dict(self.args, mode="edit", changes=terminal))
        self.assertUnchanged(before)

    def test_fork_rechecks_preview_revision_name_and_pending_save(self):
        request = self.fork_args(self.call("plan", self.args))
        before = snapshot(self.work)
        for change in (dict(preview_sha256="0"*64), dict(changes=self.changes[1:]),
                       dict(revision="0"*64), dict(new_session=self.source["session"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.call("fork", request | change)
        self.assertUnchanged(before)
        working = Path(self.source["working"]) / self.source["inputs"]["strings"]
        working.write_bytes(b"pending external save")
        before = snapshot(self.work)
        for action, args in (("plan", self.args), ("fork", request)):
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.call(action, args)
        self.assertUnchanged(before)

    def test_audit_rejects_changed_layout_origin(self):
        saved = self.call("fork", self.fork_args(self.call("plan", self.args)))
        path = Path(saved["working"]).parent / S.RECORD
        head = L.data(path)
        origin = head.pop("layout_origin")
        for invalid in (dict(head, layout_origin=dict(origin, no=origin["no"]+1)), head):
            with self.subTest(removed="layout_origin" not in invalid):
                path.write_text(json.dumps(invalid), encoding="utf8")
                before = snapshot(self.work)
                with self.assertRaises(ValueError):
                    self.call("audit", ref(saved))
                self.assertUnchanged(before)

    def test_failed_rebuild_leaves_no_partial_version_then_plain_edit_succeeds(self):
        saved = self.call("fork", self.fork_args(self.call("plan", self.args)))
        row = next(s for s in saved["model"]["segments"] if s["route"] == "D2")
        # A vertical arch axis has no projection of its prescribed up vector.
        x, y, z = row["start_m"]
        vertical = dict(airway_id=row["airway_id"], field="end_m", value=[x, y, z+2.])
        invalid = dict(ref(saved), changes=[vertical])
        before = snapshot(self.work)
        with self.assertRaises(ValueError):
            self.call("plan", invalid)
        with self.assertRaises(ValueError):
            self.call("apply", dict(invalid, mode="edit"))
        self.assertUnchanged(before)
        valid = move(row, [0., .25, 0.])[1:]
        updated = self.call("apply", dict(ref(saved), mode="edit", changes=valid))
        self.assertEqual((updated["no"], updated["state"]), (2, "clean"))
        self.assertEqual(updated["model"]["layout_origin"], self.origin)


if __name__ == "__main__":
    unittest.main()
