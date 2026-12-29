"""Synthetic sealed-row comparisons, without a project directory or native applications."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import desk_report
import sync_model as M
import sync_scenarios as C


def door(**changes):
    return dict(dict(kind="door", state="closed", position=.75, resistance_ns2_m8=.06,
                     basis="仅供测试的来源.vsm"), **changes)


def model(control=None, offset=0, flow=-3.):
    edge = dict(id=3, name="支路", width=2, height=3, k=.015, **{"from": "B", "to": "C"})
    if control is not None:
        edge["control"] = control
    row = dict(airway_id=3, airway_name=edge["name"], route="V3", segment=1, axis_layer="AX_V3",
               body="S3", start_node="B", end_node="C", start_m=[10+offset, 20, 30],
               end_m=[18+offset, 20, 30], length_m=8, width_m=2, height_m=3, k_kg_m3=.015,
               shape="rectangle", section_xy_mm=[[-1000, 0], [1000, 0], [1000, 3000], [-1000, 3000]],
               equivalent=False, u_axis=[0, 1, 0], v_axis=[0, 0, 1], vent_area_m2=6,
               mesh_area_m2=6, prism_m3=48, independent_m3s=flow, saved_m3s=None)
    M.mark_control(row, edge)
    return dict(kind="network", crs="ENZ", z_datum="Z", teaching=True,
                spec=dict(airways=[edge]), segments=[row])


def compare(old, new):
    tag = dict(session="测试", no=1, revision="a"*64, source_sha256="c"*64, flow_source="independent")
    return C._pair((tag, old), (dict(tag, no=2, revision="b"*64), new), "versions")


class ControlComparison(unittest.TestCase):
    def test_display_roundoff_preserves_tiny_changes_and_formula_guard(self):
        self.assertEqual(desk_report._cell([.1999999999999993, 8.399999999999999, 2.1000000000000085]),
                         "0.2 / 8.4 / 2.1")
        self.assertEqual(desk_report._cell([-8.9, 8.4, 107.1]), "'-8.9 / 8.4 / 107.1")
        self.assertEqual(desk_report._cell(1.e-14), 1.e-14)
        self.assertEqual(desk_report._cell(.123456789012), .123456789012)
        self.assertEqual(desk_report._cell(0.1+0.2), .3)

    def test_plain_report_keeps_legacy_digest(self):
        report = compare(model(), model(offset=-1))
        self.assertNotIn("controls", report["summary"])
        self.assertEqual(report["comparison_sha256"],
                         "07de51d27fc94b16351cf56e5e623c02a17e6c8304285860235f8280c93168d6")

    def test_position_only_with_reverse_flow_and_numeric_export(self):
        a, b = model(door()), model(door(position=.25))
        original = deepcopy((a, b))
        report = compare(a, b)
        self.assertEqual((a, b), original)
        row, = report["changes"]
        self.assertEqual(row["groups"], ["controls"])
        self.assertEqual(row["facility"], dict(label="风门", before=[16, 20, 30], after=[12, 20, 30]))
        self.assertEqual((report["summary"]["controls"], row["moved_m"]), (1, 0))
        self.assertEqual(row["fields"], {
            "control_position": dict(before=.75, after=.25, delta=-.5),
            "control_point_m": dict(before=[16, 20, 30], after=[12, 20, 30], delta=[-4, 0, 0]),
        })
        csv_text = desk_report.table(report).decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        ratio, = [r for r in rows if r["字段"] == report["labels"]["control_position"][0]]
        self.assertEqual(float(ratio["差值（对比减基准）"]), -.5)
        for text in (csv_text, json.dumps(report, ensure_ascii=False), desk_report.render(report).decode()):
            self.assertNotIn("仅供测试的来源", text)
        self.assertEqual(M.digest({k: v for k, v in report.items() if k != "comparison_sha256"}),
                         report["comparison_sha256"])

    def test_add_remove_and_open_zero(self):
        a, b = model(), model(door(state="open", resistance_ns2_m8=0))
        for old, new, missing, present in ((a, b, "before", "after"), (b, a, "after", "before")):
            row, = compare(old, new)["changes"]
            fields = row["fields"]
            self.assertEqual(fields["control_kind"][present], "风门")
            self.assertEqual(fields["control_state"][present], "开启")
            self.assertEqual(fields["control_resistance_ns2_m8"][present], 0)
            for values in fields.values():
                self.assertIsNone(values[missing])
                self.assertIsNone(values["delta"])

    def test_sealed_is_not_a_finite_resistance(self):
        sealed = door(kind="stopping", state="sealed", resistance_ns2_m8=0)
        row, = compare(model(door()), model(sealed, flow=0))["changes"]
        self.assertEqual(set(row["groups"]), {"controls", "independent"})
        self.assertEqual(row["fields"]["control_kind"]["after"], "密闭")
        self.assertEqual(row["fields"]["control_state"]["after"], "完全密闭")
        self.assertEqual(row["fields"]["control_resistance_ns2_m8"],
                         dict(before=.06, after=None, delta=None))
        added, = compare(model(), model(sealed, flow=0))["changes"]
        self.assertNotIn("control_resistance_ns2_m8", added["fields"])

    def test_changed_loss_and_point_but_no_duplicate_solver_output(self):
        a = model(door())
        row, = compare(a, model(door(resistance_ns2_m8=.12)))["changes"]
        self.assertEqual(row["facility"], dict(label="风门", before=[16, 20, 30], after=[16, 20, 30]))
        self.assertEqual(row["fields"], {"control_resistance_ns2_m8":
                                         dict(before=.06, after=.12, delta=.06)})
        moved, = compare(a, model(door(), offset=-2))["changes"]
        self.assertEqual(set(moved["groups"]), {"geometry", "controls"})
        self.assertEqual(moved["fields"]["control_point_m"]["delta"], [-2, 0, 0])
        flow, = compare(a, model(door(), flow=4))["changes"]
        self.assertEqual(flow["groups"], ["independent"])
        self.assertEqual(set(flow["fields"]), {"independent_m3s"})
        self.assertEqual(compare(a, deepcopy(a))["changes"], [])


if __name__ == "__main__":
    unittest.main()
