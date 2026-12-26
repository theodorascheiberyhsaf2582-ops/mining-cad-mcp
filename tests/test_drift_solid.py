"""Run with the bundled Python -I -B -X utf8. No third-party dependencies."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE / "src" if (BASE / "src/skills/solidcraft-control").is_dir() else BASE
QA = BASE / "qa/solid"


def _module(name, skill):
    path = ROOT / "skills" / skill / "scripts" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


solid = _module("drift_solid", "solidcraft-control")


def case():
    # Off-centre anchor and inclined axis. Adjacent joints are not part of this fixture.
    return {
        "schema": "3dmine-drifts/2", "units": "m", "crs": "测试东、北坐标", "z_datum": "测试高程",
        "design_sha256": "a"*64, "conditions_sha256": "b"*64,
        "conditions": {"schema": "3dmine-drift-conditions/2", "design_sha256": "a"*64,
                       "routes": [{"id": "斜巷", "profile": "P-2", "anchor": [11, 21]}]},
        "routes": [{"route": "斜巷", "profile": "P-2", "area_m2": 8, "length_m": 17}],
        "profiles": [{"id": "P-2", "shape": "polygon", "mesh_area_m2": 8,
                      "points": [[10, 20], [14, 20], [14, 22], [10, 22]]}],
        "segments": [{"route": "斜巷", "segment": 2, "start": [10, 20, 30], "end": [13, 20, 34],
                      "u_axis": [0, 1, 0], "v_axis": [-.8, 0, .6], "length_m": 5,
                      "from_m": 12, "to_m": 17, "normal_area_m2": 8,
                      "prism_m3": 40, "gross_m3": 40.25, "miter_delta_m3": .25}],
    }


class DriftSolid(unittest.TestCase):
    def setUp(self):
        QA.mkdir(exist_ok=True, parents=True)
        tmp = tempfile.TemporaryDirectory(dir=QA)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / "局部模型"
        self.missing = self.base / "solidcraft-cli.exe"

    def build(self, data, route="斜巷", segment=2):
        return solid.build(data, route, segment, self.out, cli=self.missing)

    def test_plan_coordinates_no_cli(self):
        data = case()
        data["commands"] = [{"command": "file.export", "params": {"path": "ignored.step"}}]
        duplicate = copy.deepcopy(data)
        result = self.build(data)
        self.assertEqual(data, duplicate)
        self.assertEqual(result["status"], "unverified")
        self.assertFalse(result["verified"])
        self.assertIsNone(result["measured"])
        self.assertEqual(result["expected"]["volume_m3"], 40)
        self.assertEqual(result["source_gross_m3"], 40.25)
        self.assertEqual(result["expected"]["center_of_mass"], [1000, 0, 2500])
        self.assertEqual(set(result["files"]), {"commands.json", "section.dxf", "transform.json", "report.json"})
        self.assertEqual(set(result["files"]), {f.name for f in self.out.iterdir()})
        for name, digest in result["files"].items():
            self.assertEqual(hashlib.sha256((self.out / name).read_bytes()).hexdigest(), digest)
        script = (self.out / "commands.json").read_text(encoding="utf-8")
        self.assertNotIn("file.export", script)
        self.assertNotIn("斜巷", script)
        steps = json.loads(script)["commands"]
        self.assertEqual(steps[0]["params"]["value"], 5000)
        self.assertEqual(steps[6]["params"]["distance"], "DriftLength")
        transform = json.loads((self.out / "transform.json").read_text(encoding="utf-8"))
        mat = transform["local_mm_to_world_m"]
        self.assertEqual([r[3] for r in mat], [10, 20, 30, 1])
        self.assertEqual([r[2]*5000+r[3] for r in mat], [13, 20, 34, 1])
        self.assertEqual(transform["section_xy_mm"], [[-1000,-1000],[3000,-1000],[3000,1000],[-1000,1000]])

    @unittest.skipUnless((ROOT / "skills/3dmine-control/scripts/view_dxf.py").is_file(), "无配套 DXF 读回脚本")
    def test_dxf_roundtrip(self):
        self.build(case())
        dxf = self.out / "section.dxf"
        self.assertIn("$INSUNITS\n70\n4\n", dxf.read_text(encoding="ascii"))
        parsed = _module("view_dxf", "3dmine-control")._parse(dxf)
        self.assertEqual(parsed["skipped"], {})
        layer, = parsed["layers"]
        ring, = layer["lines"]
        self.assertEqual(layer["name"], "SECTION_MM")
        self.assertEqual(ring, [(-1000,-1000,0),(3000,-1000,0),(3000,1000,0),(-1000,1000,0),(-1000,-1000,0)])

    def test_unknown_binary_never_runs(self):
        self.missing.write_bytes(b"wrong version")
        with mock.patch.object(solid.subprocess, "run") as execute:
            self.assertFalse(self.build(case())["verified"])
            execute.assert_not_called()

    def test_refuses_existing_directory(self):
        self.out.mkdir()
        keep = self.out / "drift.sc"
        keep.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            self.build(case())
        self.assertEqual(list(self.out.iterdir()), [keep])
        self.assertEqual(keep.read_bytes(), b"original")

    def test_rejects_unsafe_selection_before_creation(self):
        for route, segment in [("../x", 2), ("斜巷", False), ("斜巷", 0), ("斜巷", 1),
                               ("斜巷", 2.0), ("斜巷", "2"), ("X;command", 2)]:
            with self.subTest(route=route, segment=segment), self.assertRaises(ValueError):
                self.build(case(), route, segment)
        self.assertFalse(self.out.exists())

    def test_invalid_data_before_cli(self):
        for group, key, value in [
            ("root", "units", "mm"), ("root", "schema", "unknown"),
            ("profiles", "id", "A/B"), ("profiles", "shape", "expression"),
            ("profiles", "points", [[0,0],[1,0],[1,1],[0,0]]),
            ("profiles", "points", [[10,20],[14,22],[14,20],[10,22]]),
            ("profiles", "points", [[10,20],[14,20],[12,21],[14,22],[10,22]]),
            ("profiles", "points", [[10,20],[14,20],[True,22],[10,22]]),
            ("profiles", "points", [[10,20],[14,20],["2*7",22],[10,22]]),
            ("profiles", "mesh_area_m2", 7), ("segments", "length_m", "5+1"),
            ("segments", "end", [13,20,33]), ("segments", "prism_m3", 40.25),
            ("segments", "segment", True), ("segments", "to_m", 18),
            ("segments", "from_m", float("nan")), ("segments", "length_m", float("inf")),
            ("segments", "u_axis", [0,-1,0]), ("segments", "v_axis", [0,1,0]),
            ("conditions", "anchor", [0,0]),
        ]:
            data = case()
            if group == "root":
                data[key] = value
            elif group == "conditions":
                data[group]["routes"][0][key] = value
            else:
                data[group][0][key] = value
            with self.subTest(group=group, key=key, value=value), self.assertRaises(ValueError):
                self.build(data)
        data = case()
        data["segments"] *= 2
        with self.assertRaises(ValueError):
            self.build(data)
        self.assertFalse(self.out.exists())

    def test_rejects_duplicate_keys_nonfinite(self):
        for i, contents in enumerate(('{"a":0,"a":2}', '{"a":NaN}', '{"a":1e999}')):
            path = self.base / f"{i}.json"
            path.write_text(contents, encoding="utf-8")
            with self.assertRaises(ValueError):
                solid._load(path)

    def test_failure_report_is_not_verified(self):
        with mock.patch.object(solid, "_engine", return_value=(self.missing, None)), \
                mock.patch.object(solid, "_model", side_effect=ValueError("bad volume")), \
                self.assertRaisesRegex(RuntimeError, "bad volume"):
            self.build(case())
        summary = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        self.assertFalse(summary["verified"])
        self.assertEqual(summary["status"], "failed")
        self.assertIsNone(summary["measured"])

    def test_batch_preflight_and_unverified_index(self):
        data = case()
        pair = ("斜巷", 2)
        for choices in ([], [pair, pair], [pair, ("斜巷", 3)], [("斜巷",)]):
            with self.assertRaises(ValueError):
                solid.build_many(data, choices, self.out, cli=self.missing)
            self.assertFalse(self.out.exists())
        index = solid.build_many(data, [pair], self.out, cli=self.missing)
        self.assertEqual(index["status"], "unverified")
        self.assertFalse(index["verified"])
        item, = index["items"]
        self.assertEqual(item["folder"], "S0001")
        self.assertIsNone(item["step_m3"])
        report = self.out / item["folder"] / "report.json"
        self.assertEqual(hashlib.sha256(report.read_bytes()).hexdigest(), item["report_sha256"])
        self.assertEqual(json.loads((self.out / "batch.json").read_text(encoding="utf-8")), index)
        with self.assertRaises(FileExistsError):
            solid.build_many(data, [pair], self.out, cli=self.missing)

    def test_batch_failure_keeps_index(self):
        with mock.patch.object(solid, "build", side_effect=RuntimeError("bad CAD")), \
                self.assertRaisesRegex(RuntimeError, "bad CAD"):
            solid.build_many(case(), [("斜巷", 2)], self.out, cli=self.missing)
        index = json.loads((self.out / "batch.json").read_text(encoding="utf-8"))
        self.assertFalse(index["verified"])
        self.assertEqual(index["status"], "failed")
        self.assertEqual(index["failure"]["route"], "斜巷")
        self.assertEqual(index["items"], [])

    def test_real_cli_when_available(self):
        cli, reason = solid._engine(None)
        if cli is None:
            self.skipTest(reason)
        result = solid.build(case(), "斜巷", 2, self.out)
        self.assertTrue(result["verified"])
        self.assertEqual(result["measured"]["sketch_dof"], 0)
        self.assertFalse(result["measured"]["interference"]["applicable"])
        self.assertEqual(result["measured"]["step"]["matched_vertices"], 8)
        for key, volume in (("native",40), ("step",40), ("parameter_test",42)):
            measured = result["measured"][key]
            self.assertTrue(measured["closed"])
            self.assertAlmostEqual(measured["volume_m3"], volume, places=7)
            self.assertEqual(measured["faces"], 6)
        for filename in ("drift.sc", "drift.step"):
            self.assertEqual(hashlib.sha256((self.out/filename).read_bytes()).hexdigest(), result["files"][filename])


if __name__ == "__main__":
    unittest.main()
