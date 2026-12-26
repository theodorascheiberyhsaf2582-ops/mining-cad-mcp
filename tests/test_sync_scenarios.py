"""Offline plan, fork and comparison regression tests using a synthetic mine only."""
import codecs
from copy import deepcopy
import csv
from hashlib import sha256
from html import unescape
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import desk_api
import desk_report
import mine_link as L
import sync_model as M
import sync_scenarios as C
import sync_store as S


def change(i, field, value):
    return dict(airway_id=i, field=field, value=value)


def batch():
    # The rectangular section is rotated with no change in area. Only the length
    # change contributes to the prism delta. Branch 3 is in a parallel loop.
    return [change(11, "length_m", 30), change(11, "width_m", 3),
            change(11, "height_m", 4), change(3, "k_kg_m3", .024)]


def key(state):
    return dict(session=state["session"], revision=state["revision"])


def snapshot(root):
    return {p.relative_to(root): (sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns)
            if p.is_file() else None for p in root.rglob("*")}


class Scenarios(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        vent = L.mod("vent_bridge")
        for stub in (patch.object(vent, "template", side_effect=vent.VError("offline")),
                     patch.object(L.mod("drift_solid"), "_engine", return_value=(None, "offline"))):
            stub.start()
            self.addCleanup(stub.stop)
        self.desk = desk_api.Desk(self.work)
        self.addCleanup(self.desk.close)

    def new(self, name="基准"):
        return self.desk.request("new", dict(session=name, demo=True))

    def call(self, action, state, **options):
        return self.desk.request(action, dict(key(state), **options))

    def edit(self, state, changes):
        plan = self.call("plan", state, changes=changes)
        return self.call("apply", state, mode="edit", changes=changes,
                         preview_sha256=plan["preview_sha256"])

    def test_preview_read_only_then_batch_edit_matches_sealed_comparison(self):
        original = self.new()
        before = snapshot(self.work)
        changes = batch()
        with patch.object(M, "make", side_effect=AssertionError("draft built a native project")):
            plan = self.call("plan", original, changes=changes)
            repeated = self.call("plan", original, changes=changes[::-1])
        self.assertEqual(plan, repeated)
        self.assertEqual(before, snapshot(self.work))
        self.assertEqual(plan["mode"], "draft")
        self.assertEqual(plan["target"]["revision"], plan["preview_sha256"])
        self.assertIsNone(plan["target"]["no"])
        self.assertFalse(plan["production_approval"] or plan["native_solver_verified"])
        self.assertLess(plan["independent_check"]["max_flow_residual_m3s"], 1e-6)
        summary = plan["summary"]
        self.assertEqual((summary["airways"], summary["changed"], summary["parameters"],
                          summary["geometry"], summary["independent"]), (12, 5, 2, 1, 4))
        self.assertEqual(summary["saved"], 0)
        self.assertIsNone(summary["max_saved_delta_m3s"])
        self.assertAlmostEqual(summary["length_m"]["delta"], 4)
        self.assertAlmostEqual(summary["prism_m3"]["delta"], 48)
        self.assertAlmostEqual(summary["max_move_m"], 4)
        fields = {row["airway_id"]: row["fields"] for row in plan["changes"]}
        self.assertEqual(set(fields), {3, 4, 5, 6, 11})
        self.assertEqual(fields[11]["end_m"]["delta"], [4, 0, 0])
        self.assertNotIn("mesh_area_m2", fields[11])
        profile = fields[11]["profile_change"]
        self.assertNotEqual(profile["before"], profile["after"])
        self.assertAlmostEqual(fields[3]["resistance"]["after"], 2 * fields[3]["resistance"]["before"])
        self.assertLess(fields[3]["independent_m3s"]["delta"], 0)
        self.assertAlmostEqual(fields[3]["independent_m3s"]["delta"], -fields[5]["independent_m3s"]["delta"])
        updated = self.call("apply", original, mode="edit", changes=changes,
                            preview_sha256=plan["preview_sha256"], reason="组合调整")
        self.assertEqual((updated["no"], updated["state"]), (2, "clean"))
        entry = updated["history"][-1]
        self.assertEqual(entry["reason"], "组合调整")
        self.assertEqual(set(entry["fields"]), {"node:J", "edge:11:width", "edge:11:height", "edge:3:k"})
        before = snapshot(self.work)
        result = self.call("compare", updated)
        self.assertEqual(snapshot(self.work), before)
        self.assertEqual(result["mode"], "versions")
        self.assertEqual(result["base"]["revision"], original["revision"])
        self.assertEqual(result["target"]["revision"], updated["revision"])
        self.assertEqual(result["summary"], summary)
        self.assertEqual(result["changes"], plan["changes"])

    def test_wrong_digest_stale_revision_or_existing_name_does_not_publish(self):
        state = self.new()
        changes = batch()
        plan = self.call("plan", state, changes=changes)
        options = dict(changes=changes, preview_sha256=plan["preview_sha256"])
        self.new("已占用")
        before = snapshot(self.work)
        for name in (state["session"], "已占用"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.call("fork", state, new_session=name, **options)
        for invalid in (dict(changes=changes[:1]), dict(preview_sha256="0"*64)):
            for action, args in (("apply", dict(mode="edit")), ("fork", dict(new_session="新方案"))):
                with self.subTest(action=action, invalid=invalid), self.assertRaisesRegex(ValueError, "预览"):
                    self.call(action, state, **args, **(options | invalid))
        with self.assertRaisesRegex(ValueError, "预览"):
            self.call("fork", state, new_session="缺少摘要", changes=changes)
        self.assertEqual(before, snapshot(self.work))
        current = self.edit(state, [change(12, "length_m", 27)])
        before = snapshot(self.work)
        for action, args in (("plan", dict(changes=changes)), ("compare", {}),
                             ("fork", dict(new_session="新方案", **options)), ("apply", dict(mode="edit", **options))):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "版本"):
                self.call(action, state, **args)
        with self.assertRaisesRegex(ValueError, "预览"):
            self.call("apply", current, mode="edit", **options)
        with self.assertRaisesRegex(ValueError, "预览"):
            self.call("fork", current, new_session="混版", from_no=1, **options)
        self.assertEqual(before, snapshot(self.work))

    def test_unprocessed_save_on_either_side_blocks_read_and_publish(self):
        state = self.new()
        other = self.call("fork", state, new_session="副方案")
        options = dict(other_session=other["session"], other_revision=other["revision"])
        comparison = self.call("compare", state, **options)
        plan = self.call("plan", other, changes=batch())
        proposed = dict(changes=batch(), preview_sha256=plan["preview_sha256"])
        (Path(other["working"]) / other["inputs"]["strings"]).write_bytes(b"pending user save")
        before = snapshot(self.work)
        requests = [("plan", other, dict(changes=batch())),
                    ("fork", other, dict(new_session="未交接", **proposed)),
                    ("apply", other, dict(mode="edit", **proposed)),
                    ("compare", state, options),
                    ("comparison_export", state, dict(options, comparison_sha256=comparison["comparison_sha256"]))]
        for action, source, args in requests:
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "保存"):
                self.call(action, source, **args)
        self.assertEqual(snapshot(self.work), before)

    def test_save_during_staged_fork_preserves_user_bytes_and_discards_stage(self):
        state = self.new()
        plan = self.call("plan", state, changes=batch())
        working = Path(state["working"])
        path = working / state["inputs"]["strings"]
        root = working.parent
        record = (root / S.RECORD).read_bytes()
        sealed = snapshot(root / S.VERSIONS)
        make = M.make

        def save_while_building(*args, **kwargs):
            doc = make(*args, **kwargs)
            path.write_bytes(b"another application saved this")
            return doc

        with patch.object(M, "make", side_effect=save_while_building), self.assertRaisesRegex(ValueError, "保存"):
            self.call("fork", state, new_session="正在生成", changes=batch(), preview_sha256=plan["preview_sha256"])
        self.assertEqual(path.read_bytes(), b"another application saved this")
        self.assertEqual((root / S.RECORD).read_bytes(), record)
        self.assertEqual(snapshot(root / S.VERSIONS), sealed)
        self.assertEqual(list(root.parent.iterdir()), [root])

    def test_fork_isolated_and_historical_copy_keeps_origin(self):
        state = self.new()
        plan = self.call("plan", state, changes=batch())
        root = Path(state["working"]).parent
        before = snapshot(root)
        fork = self.call("fork", state, new_session="方案乙", changes=batch(),
                         preview_sha256=plan["preview_sha256"], reason="支路调整")
        self.assertEqual(snapshot(root), before)
        self.assertEqual(fork["source_sha256"], state["source_sha256"])
        self.assertNotEqual(fork["model"]["generation"], state["model"]["generation"])
        self.assertEqual(fork["no"], 1)
        self.assertEqual(fork["history"][0]["forked_from"], dict(key(state), no=1))
        self.assertEqual(fork["history"][0]["reason"], "支路调整")
        self.assertEqual(fork["flow_source"], "independent")
        self.assertTrue(all(s["saved_m3s"] is None for s in fork["model"]["segments"]))
        diff = self.call("compare", state, other_session=fork["session"], other_revision=fork["revision"])
        self.assertEqual(diff["mode"], "sessions")
        self.assertEqual(diff["changes"], plan["changes"])
        self.assertEqual(diff["summary"], plan["summary"])
        edited = self.edit(fork, [change(11, "length_m", 31)])
        with self.assertRaisesRegex(ValueError, "版本"):
            self.call("compare", state, other_session=fork["session"], other_revision=fork["revision"])
        clone = self.call("fork", edited, new_session="乙初版", from_no=1)
        self.assertEqual(clone["history"][0]["forked_from"], dict(key(fork), no=1))
        same = self.call("compare", edited, from_no=1, other_session=clone["session"], other_revision=clone["revision"])
        self.assertEqual(same["summary"]["changed"], 0)
        self.assertEqual(same["changes"], [])
        self.assertEqual(snapshot(root), before)
        self.assertTrue(S.audit(self.work, fork["session"])["clean"])

    def test_history_crosses_intermediate_receipt_and_rejects_broken_chain(self):
        first = self.new()
        second = self.edit(first, [change(11, "length_m", 27)])
        third = self.edit(second, [change(11, "length_m", 29)])
        for options in (dict(from_no=3), dict(from_no=True), dict(to_no=4), dict(from_no=0)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.call("compare", third, **options)
        diff = self.call("compare", third, from_no=1, to_no=3)
        self.assertAlmostEqual(diff["summary"]["length_m"]["delta"], 3)
        reverse = self.call("compare", third, from_no=3, to_no=1)
        self.assertAlmostEqual(reverse["summary"]["length_m"]["delta"], -3)
        # Revise both the first receipt and its own history entry consistently.
        # The head and both selected versions still verify individually. Only
        # checking the unselected middle receipt reveals the broken parent link.
        root = Path(third["working"]).parent
        head = S._record(root)
        path = Path(first["folder"]) / "回执.json"
        receipt = json.loads(path.read_text("utf8"))
        receipt["entry"]["reason"] = "改写旧版说明"
        head["history"][0] = dict(receipt["entry"], sha256=M.digest(receipt))
        S.write(path, receipt)
        S.write(root / S.RECORD, head)
        S.version(root, head, 1)
        S.version(root, head, 3)
        before = snapshot(self.work)
        for action, args in (("compare", {}), ("fork", dict(new_session="旧版")),
                             ("comparison_export", dict(comparison_sha256=diff["comparison_sha256"]))):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "回执"):
                self.call(action, third, from_no=1, **args)
        self.assertEqual(snapshot(self.work), before)

    def test_shared_node_and_length_constraints_apply_to_whole_batch(self):
        state = self.new()
        before = snapshot(self.work)
        moved = change(11, "start_m", [8, 25, 111])
        length = change(11, "length_m", 28)
        invalid = [
            [length, moved],
            [moved, length],
            [length, change(3, "end_m", [8, 25, 111])],  # node D, reached through a different airway
            [length, change(11, "start_m", None)],
            [length, change(11, "start_m", ["bad", 24, 111])],
            [moved, change(3, "end_m", [8, 26, 111])],
            [length, change(11, "end_m", [38, 24, 111])],
            [change(3, "length_m", 50)],
            [change(11, "width_m", 4)],
            [change(11, "width_m", -1)],
            [change(11, "height_m", True)],
        ]
        for changes in invalid:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.call("plan", state, changes=changes)
        valid = self.call("plan", state, changes=[moved, change(3, "end_m", [8, 25, 111])])
        self.assertEqual({row["airway_id"] for row in valid["changes"] if "geometry" in row["groups"]},
                         {3, 4, 11})
        self.assertEqual(snapshot(self.work), before)

    def test_non_teaching_fixture_requires_basis_for_edit_and_fork(self):
        base = M.example()
        base["teaching"] = base["placement"]["teaching"] = False
        base["pin"] = M.digest([base["spec"], base["placement"]])
        state = S.new_session(self.work, "模拟工程", lambda seed: (base, base["spec"], "open", "测试", {}))
        plan = self.call("plan", state, changes=batch())
        self.assertFalse(plan["teaching"])
        before = snapshot(self.work)
        proposed = dict(changes=batch(), preview_sha256=plan["preview_sha256"])
        for reason in ("", "   ", "第一行\n第二行", "超" * 257):
            for action, args in (("apply", dict(mode="edit")), ("fork", dict(new_session="无依据"))):
                with self.subTest(reason=reason, action=action), self.assertRaises(ValueError):
                    self.call(action, state, **args, **proposed, reason=reason)
        self.assertEqual(snapshot(self.work), before)
        reason = "合成数据对比试验"
        fork = self.call("fork", state, new_session="复核", **proposed, reason=reason)
        edited = self.call("apply", state, mode="edit", **proposed, reason=reason)
        for result in (fork, edited):
            self.assertFalse(result["teaching"] or result["production_approval"])
            self.assertEqual(result["history"][-1]["reason"], reason)

    def test_incompatible_references_and_segment_identity_cannot_be_paired(self):
        state = self.new()
        root = Path(state["working"]).parent
        _, doc = S.version(root, S._record(root))
        tag = dict(key(state), source_sha256=state["source_sha256"])
        variants = [
            ("kind", "report"), ("teaching", False), ("crs", "另一个坐标系"), ("z_datum", "另一高程基准"),
            ("spec.surface_elevation_m", 123), ("segment.axis_layer", "AX_other"),
            ("segment.start_node", "B"), ("segment.body", "S0002"), ("segment.airway_id", 2),
        ]
        for field, value in variants:
            other = deepcopy(doc)
            target = {"": other, "spec": other["spec"], "segment": other["segments"][0]}
            scope, _, name = field.rpartition(".")
            target[scope][name] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                C._pair((tag, doc), (tag, other), "sessions")

    def test_saved_zero_is_distinct_from_missing_and_independent_flow(self):
        state = self.new()
        root = Path(state["working"]).parent
        _, doc = S.version(root, S._record(root))
        tag = dict(key(state), source_sha256=state["source_sha256"])
        sample = deepcopy(doc)
        sample["segments"][0]["saved_m3s"] = 0.
        result = C._pair((tag, doc), (tag, sample), "sessions")
        row, = result["changes"]
        self.assertEqual(row["groups"], ["saved"])
        self.assertEqual(row["fields"]["saved_m3s"], dict(before=None, after=0, delta=None))
        self.assertIsNone(result["summary"]["max_saved_delta_m3s"])
        self.assertEqual(result["summary"]["max_independent_delta_m3s"], 0)
        doc["segments"][0]["saved_m3s"] = 2.5
        result = C._pair((tag, doc), (tag, sample), "sessions")
        self.assertEqual(result["summary"]["max_saved_delta_m3s"], 2.5)
        self.assertEqual(result["changes"][0]["fields"]["saved_m3s"]["delta"], -2.5)

    def test_bundle_recomputes_pins_and_preserves_numeric_csv_and_safe_html(self):
        name = "=SUM(1,2) & {{report}}"
        state = self.edit(self.new(name), batch())
        report = self.call("compare", state)
        expected = report["comparison_sha256"]
        tampered = deepcopy(report)
        tampered["summary"]["changed"] = 999
        with self.assertRaisesRegex(ValueError, "摘要"):
            desk_report.export(self.work, tampered, expected)
        with self.assertRaisesRegex(ValueError, "摘要"):
            self.call("comparison_export", state, comparison_sha256="0"*64)
        self.assertFalse((self.work / "工作台导出").exists())
        bundle = self.call("comparison_export", state, comparison_sha256=expected)
        folder = Path(bundle["index"]).parent
        actual = {p.name: sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
        self.assertEqual(set(actual), {"index.html", "逐段差异.csv", "对比数据.json", "校验清单.json"})
        self.assertEqual(bundle["files"], actual)
        manifest = json.loads(Path(bundle["manifest"]).read_text("utf8"))
        self.assertEqual(manifest["comparison_sha256"], expected)
        self.assertEqual(manifest["files"], {k: v for k, v in actual.items() if k != "校验清单.json"})
        self.assertFalse(manifest["production_approval"] or manifest["native_solver_verified"])
        data = json.loads((folder / "对比数据.json").read_text("utf8"))
        self.assertEqual(data, json.loads(desk_api.encode(report)))
        self.assertEqual(M.digest({k: v for k, v in data.items() if k != "comparison_sha256"}), expected)

        raw = Path(bundle["csv"]).read_bytes()
        self.assertTrue(raw.startswith(codecs.BOM_UTF8))
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
        self.assertEqual(len(rows), sum(len(row["fields"]) for row in report["changes"]))
        for row in rows:
            self.assertEqual(row["基准会话"], "'" + name)
            self.assertEqual(row["对比会话"], "'" + name)
            self.assertEqual(row["对比摘要"], expected)
        width, = [row for row in rows if row["字段"] == "通风宽度"]
        self.assertEqual(float(width["差值（对比减基准）"]), -1)
        page = Path(bundle["index"]).read_text("utf8")
        self.assertIn("default-src 'none'", page)
        self.assertIn("connect-src 'none'", page)
        title, = re.findall(r"<title>(.*?)</title>", page, re.S)
        self.assertEqual(unescape(title), f"{name} 与 {name} · 方案对比")
        self.assertNotIn(" & ", title)
        embedded, = re.findall(r'<script type="application/json" id="report">(.*?)</script>', page, re.S)
        self.assertEqual(json.loads(embedded), data)

    def test_untrusted_labels_cannot_end_script_or_become_formulas(self):
        state = self.edit(self.new(), [change(11, "length_m", 25)])
        report = self.call("compare", state)
        attack = "</script><img src=x onerror=alert(1)>&"
        report["changes"][0]["name"] = attack
        page = desk_report.render(report).decode("utf8")
        self.assertNotIn(attack, page)
        self.assertIn(r"\u003c/script\u003e", page)
        for label in ("=1+1", "  +1", "\t-99", "＠cmd", "＝2", "\u200b@x", "\n@x"):
            with self.subTest(label=label):
                report["changes"][0]["route"] = label
                rows = csv.DictReader(io.StringIO(desk_report.table(report).decode("utf-8-sig")))
                self.assertTrue(next(rows)["井巷"].startswith("'"))


    def _h_save(self, state, move, member=None):
        import native_geometry as G
        member = member or G.cab.PROJECT
        raw = (Path(state["folder"]) / "shared" / "source.dxf").read_bytes()
        model = G._parse(raw)
        updated = model._replace(strings=[move(line) for line in model.strings])
        path = Path(state["working"]) / member
        path.write_bytes(G._render(updated)[member])
        return S.status(self.work, state["session"], inspect=True, verify=True)

    def test_h_open_requires_current_clean_desktop_copy(self):
        import h_session
        state = self.new()
        args = dict(**key(state), open_in_3dmine=True)
        self.desk.desktop = True
        with patch.object(h_session, "launch", return_value=dict(app_started=True, exited=False)) as launch:
            for change in (dict(open_in_3dmine=False), dict(open_in_3dmine=1),
                           dict(revision="0" * 64), dict(path=state["folder"])):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    self.desk.request("open_h", dict(args, **change))
            self.desk.desktop = False
            with self.assertRaises(ValueError):
                self.desk.request("open_h", args)
            self.desk.desktop = True
            launch.assert_not_called()
            result = self.desk.request("open_h", args)
            p = Path(state["working"]) / "geometry.3dp"
            launch.assert_called_once_with(p, sha256(p.read_bytes()).hexdigest())
            self.assertEqual(result["copy"], str(p))
            self.assertTrue(result["ok"] and result["verified_copy"])
            self.assertFalse(result["active_view_verified"] or result["production_approval"])
            p.write_bytes(b"pending")
            with self.assertRaises(ValueError):
                self.desk.request("open_h", args)
            self.assertEqual(launch.call_count, 1)

    def test_editp_single_marker_waits_for_review_then_publishes(self):
        import time
        src, dst = (34, 24, 111), (37, 24, 111)
        def move(line):
            if line.layer.startswith("UG_NODES_MC_") and line.vertices == (src,):
                return line._replace(vertices=(dst,))
            return line
        st = self.new()
        review = self._h_save(st, move)
        self.assertEqual(review["state"], "review", review.get("errors"))
        self.assertEqual(review["merged"], {"node:J": list(dst)})
        self.assertEqual(review["marker_moves"]["3dmine"]["J"],
                         dict(before=list(src), after=list(dst)))
        watcher = S.Watcher(self.work, interval=.02, settle=.01)
        try:
            watcher.start(st["session"])
            until = time.monotonic() + 5
            while watcher.info(st["session"])["phase"] in ("watching", "settling") and time.monotonic() < until:
                time.sleep(.025)
            self.assertEqual(watcher.info(st["session"])["phase"], "review")
            self.assertEqual(S.status(self.work, st["session"])["no"], 1)
        finally:
            watcher.close()
        after = S.apply(self.work, st["session"], st["revision"], ticket=review["ticket"])
        self.assertEqual(after["no"], 2)
        self.assertIn("标记", after["history"][-1]["reason"])
        self.assertEqual(set(after["history"][-1]["fields"]), {"node:J"})
        segment = next(r for r in after["model"]["segments"] if r["airway_id"] == 11)
        self.assertEqual(segment["end_m"], list(dst))
        self.assertEqual(segment["length_m"], 29)
        with self.assertRaises(ValueError):
            S.apply(self.work, st["session"], st["revision"], ticket=review["ticket"])
        self.assertEqual(self._h_save(st, move)["state"], "blocked")

    def test_editp_ambiguous_or_inconsistent_changes_are_rejected(self):
        state = self.new()
        src, other, dst = (34, 24, 111), (34, -24, 99), (37, 24, 111)
        for case in ("collision", "multiple", "swapped", "inconsistent", "newshape", "unmapped"):
            def move(line):
                if line.layer.startswith("UG_NODES_MC_"):
                    if line.vertices == (src,):
                        if case == "newshape":
                            return line._replace(vertices=(src, dst))
                        point = other if case in ("collision", "swapped") else dst
                        return line._replace(vertices=(point,))
                    if line.vertices == (other,) and case in ("multiple", "swapped"):
                        point = src if case == "swapped" else (37, -24, 99)
                        return line._replace(vertices=(point,))
                if case == "inconsistent" and line.layer == "AX_V11":
                    return line._replace(vertices=(line.vertices[0], (38, 24, 111)))
                if case == "unmapped" and line.layer == "CUT_V11":
                    return line._replace(vertices=tuple((x+5, y, z) for x,y,z in line.vertices))
                return line
            with self.subTest(case=case):
                review = self._h_save(state, move)
                self.assertEqual(review["state"], "blocked")
                with self.assertRaises(ValueError):
                    S.apply(self.work, state["session"], state["revision"], ticket=review["ticket"])
                self.assertEqual(S.status(self.work, state["session"])["no"], 1)

    def test_editp_string_axis_and_marker_agree(self):
        import native_geometry as G
        import sync_returns as R
        st = self.new()
        def move(line):
            if line.layer.startswith("UG_NODES_MC_") or line.layer == "AX_V11":
                return line._replace(vertices=tuple((37,24,111) if p == (34,24,111) else p for p in line.vertices))
            return line
        result = self._h_save(st, move, G.cab.STRINGS)
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["marker_moves"], {})
        self.assertEqual(result["merged"], {"node:J": [37,24,111]})
        self.assertEqual(R._from_h([10000.12346, -20000.11111, 10],
                                   [10000.123455, -20000.1111123, 8]),
                         [10000.123455, -20000.1111123, 10])


if __name__ == "__main__":
    unittest.main()
