"""Exercise the data shipped to the viewer without needing a CAD application."""
import base64
from copy import deepcopy
import gzip
from importlib.util import module_from_spec,spec_from_file_location
import json
from pathlib import Path
import struct
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
EXAMPLE=ROOT/"examples/yunxiu"
ASSET=ROOT/"skills/mining-cad/scripts/yunxiu/scene.json"
spec=spec_from_file_location("yx_checks",EXAMPLE/"verify.py")
checks=module_from_spec(spec)
spec.loader.exec_module(checks)


class Underground(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        packed=json.loads(ASSET.read_bytes())
        cls.meta=packed["info"]
        raw=gzip.decompress(base64.b64decode(packed["glb"],validate=True))
        doc=json.loads(raw[20:20+struct.unpack_from("<I",raw,12)[0]])
        cls.items={n["extras"]["id"]:n["extras"] for n in doc["nodes"]}

    def test_west_flow_cross_check(self):
        import sys
        original=sys.path[:]
        try:
            s=spec_from_file_location("yx_west",EXAMPLE/"west_check.py")
            west=module_from_spec(s)
            s.loader.exec_module(west)
            result=west.check()
        finally:
            sys.path[:]=original
        self.assertEqual(result["branches"],199)
        self.assertAlmostEqual(result["v088_cycle"],-1.945030963,places=6)
        self.assertAlmostEqual(result["v088_nodal"],result["v088_cycle"],places=6)
        self.assertLess(result["max_delta_m3s"],1e-4)
        for step in ("solver","save","reopen"):
            self.assertFalse(result[f"native_{step}_verified"])

    def test_physical_links_and_all_routes(self):
        d=checks.network(self.items,self.meta)
        self.assertEqual((d["nodes"],d["axes"],d["cycles"],d["linked_collars"],d["routes"]),(201,238,38,4,5))
        bad=deepcopy(self.items)
        bad["A08"]["p"][2]+=.1
        with self.assertRaisesRegex(ValueError,"PORT"):
            checks.network(bad,self.meta)
        bad=deepcopy(self.meta)
        bad["routes"][1]["segments"][0]=1
        with self.assertRaises(ValueError):
            checks.network(self.items,bad)

    def test_distribution_branches_reach_stopes(self):
        d=checks.utilities(self.items,self.meta)
        self.assertEqual((d["branch_junctions"],d["stope_ends"],d["surface_ends"]),(47,25,6))
        bad=deepcopy(self.items)
        bad["FB-760-3"]["path"][0][1]+=.01
        with self.assertRaisesRegex(ValueError,"FB-760-3"):
            checks.utilities(bad,self.meta)
        bad=deepcopy(self.items)
        bad["DR-M"]["path"][-1][0]+=100
        with self.assertRaisesRegex(ValueError,"C05"):
            checks.utilities(bad,self.meta)

    def test_ventilation_reference_matches_numeric_precision(self):
        reference=checks.read(EXAMPLE/"f5_reference.json")
        self.assertEqual(self.meta["reference"],reference)
        flows={int(i):v for i,v in reference["stored_flow"].items()}
        net={n:0 for n in self.meta["nodes"]}
        differences=[]
        for m in self.items.values():
            if m.get("q") is None:continue
            a,b=m["nodes"]
            v=flows[m["axis"]]
            net[a]-=v;net[b]+=v
            differences.append(abs(v-m["q"]))
        self.assertEqual(len(differences),196)
        for i,a,b in [(239,"F0","ATM"),(240,"ATM","A0"),(241,"ATM","PORT")]:
            net[a]-=flows[i];net[b]+=flows[i]
        self.assertAlmostEqual(max(map(abs,net.values())),reference["max_balance_m3s"],places=12)
        self.assertLessEqual(max(differences),reference["max_abs_delta"]+1e-13)
        self.assertLess(reference["max_abs_delta"],.000007)
        self.assertEqual([k for k in sorted(flows) if flows[k]<0],[88,117,146,175])

    def test_local_paths_stay_in_example(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            model=root/"model"
            model.mkdir()
            (root/"other.txt").write_bytes(b"other")
            with self.assertRaises(ValueError):
                checks.rel(model,"../other.txt")

    def test_road_connectors_and_elevation(self):
        d=checks.roads(self.items,self.meta)
        self.assertEqual((d["connected"],d["stations"],d["common_junctions"]),(11,928,11))
        bad=deepcopy(self.items)
        bad["R06"]["profile"][-1][3]+=.5
        with self.assertRaises(ValueError):
            checks.roads(bad,self.meta)


if __name__=="__main__":
    unittest.main()
