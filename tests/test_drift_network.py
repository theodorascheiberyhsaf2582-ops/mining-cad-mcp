"""Pure standard-library regression tests. No installed skills or templates required."""
from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import unittest

SCRIPTS = next(path for root in Path(__file__).resolve().parents
               for path in (root/"skills"/"ventsim-control"/"scripts", root/"ventsim-control"/"scripts")
               if (path/"drift_network.py").is_file())
sys.path.insert(0, str(SCRIPTS))
try:
    from drift_network import convert
finally:
    sys.path.pop(0)


K = dict(source="虚拟教学条件", k_kg_m3=0.012)


def _profile(shape):
    definition = dict(id="P", shape=shape, source="虚拟断面")
    arcs = []
    sag = 0.
    if shape == "rectangle":
        definition.update(width=4, height=3)
        width, height, mesh_h, mesh, area = 4, 3, 3, 12, 12
        pts = [[-2,0],[2,0],[2,3],[-2,3]]
    elif shape == "polygon":
        # Right triangle, deliberately clockwise in conditions.
        pts = [[0,0],[8,0],[0,2]]
        definition.update(points=[pts[0],pts[2],pts[1]])
        width, height, mesh_h, mesh, area = 8, 2, 2, 8, 8
    else:
        # One chord per arc. Tangent triangles have sides 3, 4, 5.
        definition.update(width=8, spring_height=4, rise=2, side_radius=1, segments_per_arc=1)
        t = math.atan2(4,3)
        arcs = [dict(u_m=3, v_m=4, radius_m=1, start_rad=0, end_rad=t),
                dict(u_m=0, v_m=0, radius_m=6, start_rad=t, end_rad=math.pi-t),
                dict(u_m=-3, v_m=4, radius_m=1, start_rad=math.pi-t, end_rad=math.pi)]
        pts = [[-4,0],[4,0],[4,4],[3.6,4.8],[-3.6,4.8],[-4,4]]
        width, height, mesh_h, mesh, area = 8, 6, 4.8, 38.08, 44.09333513455985
        sag = 1.2
    row = dict(id="P", shape=shape, source="虚拟断面", points=pts, arcs=arcs, width_m=width,
               height_m=height, mesh_height_m=mesh_h, mesh_area_m2=mesh, true_area_m2=area,
               max_sagitta_m=sag)
    return definition, row


def network(shape="rectangle", mode="loop"):
    definition, profile = _profile(shape)
    data = dict(schema="3dmine-drifts/2", name="教学样例", crs="教学平面", z_datum="教学高程", units="m",
                design_sha256="a"*64, conditions_sha256="b"*64, profiles=[profile],
                conditions=dict(schema="3dmine-drift-conditions/2", design_sha256="a"*64,
                                routes=[], profiles=[definition]),
                routes=[], nodes=[], network=[], segments=[], warnings=["源警示"])
    coords = {1:[0,0,0], 2:[5,0,0], 3:[10,0,0], 4:[5,4,0]}
    paths = {"ACCESS":[1,2,3], "D1":[2,4]}
    if mode == "loop":
        paths["D2"] = [4,3]
    if mode == "disconnected":
        paths["ACCESS"] = [1,3]
        coords[2] = [5,2,0]
    degree = {i:0 for i in coords}
    members = {i:set() for i in coords}
    for route, path in paths.items():
        a, b = coords[path[0]], coords[path[-1]]
        length = math.dist(a,b)
        reachable = mode != "disconnected" or route == "ACCESS"
        data["conditions"]["routes"].append(dict(id=route, source="教学轴线", profile="P",
                                                anchor=[0,1], up=[0,0,1]))
        data["routes"].append(dict(route=route, profile="P", length_m=length, reachable=reachable,
                                   area_m2=profile["mesh_area_m2"], within_boundary=True))
        data["segments"].append(dict(route=route, segment=1, start=list(a), end=list(b),
                                     from_m=0, to_m=length, length_m=length, within_boundary=True,
                                     normal_area_m2=profile["mesh_area_m2"]))
        start = 0.
        for left, right in zip(path,path[1:]):
            d = math.dist(coords[left],coords[right])
            data["network"].append(dict(route=route, segment=1, start_node=left, end_node=right,
                                        from_m=start, to_m=start+d, length_m=d))
            for i in [left,right]:
                degree[i] += 1
                members[i].add(route)
            start += d
    for i, xyz in coords.items():
        reachable = mode != "disconnected" or i in (1,3)
        data["nodes"].append(dict(id=i, xyz=xyz, degree=degree[i], routes=sorted(members[i]),
                                  reachable=reachable))
    data["metrics"] = dict(length_m=sum(s["length_m"] for s in data["segments"]))
    return data


class DriftNetworkTests(unittest.TestCase):
    def test_geometry_only(self):
        data = network(mode="tree")
        copy = deepcopy(data)
        result = convert(data)
        self.assertEqual(data, copy)
        self.assertEqual(result["status"], "needs_conditions")
        self.assertIsNone(result["spec"])
        self.assertEqual(result["metrics"]["cycles"], 0)
        self.assertEqual(result["metrics"]["total_length_m"], 14)
        self.assertTrue(any("回风" in w for w in result["warnings"]))
        self.assertTrue(any("源警示" in w for w in result["warnings"]))
        self.assertTrue(all("k_kg_m3" not in e for e in result["airways"]))
        self.assertEqual((result["crs"],result["z_datum"]), ("教学平面","教学高程"))
        json.dumps(result, allow_nan=False)

    def test_split_segment_and_stable_numbering(self):
        data = network()
        out = convert(data,K)
        self.assertEqual(out["status"], "ready_initial")
        self.assertEqual(out["metrics"]["cycles"],1)
        self.assertEqual(out["metrics"]["components"],1)
        self.assertEqual([e["id"] for e in out["airways"]],[1,2,3,4])
        self.assertEqual([e["from_m"] for e in out["airways"][:2]], [0,5])
        self.assertEqual([e["segment"] for e in out["airways"][:2]], [1,1])
        self.assertEqual(out["airways"][0]["perimeter_m"],14)
        for branch in out["spec"]["airways"]:
            self.assertEqual(set(branch),{"id","name","from","to","width","height","k"})
            self.assertEqual((branch["width"],branch["height"],branch["k"]), (4,3,0.012))
        for key in ("nodes","routes","segments","network"):
            data[key].reverse()
        self.assertEqual(convert(data,K),out)

    def test_friction_override_and_partial_input(self):
        partial = dict(source="虚拟教学", k_by_route={"ACCESS":.014}, k_by_id={"1":.011})
        out = convert(network(),partial)
        self.assertEqual(out["status"],"needs_conditions")
        self.assertEqual(len(out["missing"]),2)
        self.assertIsNone(out["spec"])
        out = convert(network(),dict(partial,k_kg_m3=.013))
        self.assertEqual([a["k"] for a in out["spec"]["airways"]], [.011,.014,.013,.013])
        self.assertIsNone(convert(network(),{"k_kg_m3":.012})["spec"])

    def test_disconnected_and_unconfirmed_boundary(self):
        out = convert(network(mode="disconnected"), K)
        self.assertEqual(out["metrics"]["components"],2)
        self.assertEqual(out["status"],"needs_review")
        self.assertIsNone(out["spec"])
        for table in ("routes","segments"):
            data = network()
            data[table][0]["within_boundary"] = False
            out = convert(data,K)
            self.assertIsNone(out["spec"])
            self.assertIn("边界", out["review"][0])

    def test_nonrectangle_requires_choice(self):
        data = network("three_center")
        self.assertEqual(convert(data,K)["status"], "needs_review")
        self.assertEqual(convert(data)["status"], "needs_conditions")
        for args in (dict(equivalent_rectangle=True),dict(section_policy="area_perimeter")):
            out = convert(data,dict(K,**args))
            self.assertEqual(out["status"],"needs_review")
            self.assertIn("无等面积",out["review"][0])
            self.assertIsNone(out["spec"])
            self.assertEqual(out["profiles"][0]["points"],data["profiles"][0]["points"])

    def test_explicit_area_resistance(self):
        out = convert(network("three_center"), dict(K,section_policy="area_resistance"))
        self.assertEqual(out["status"],"ready_initial")
        edge = out["airways"][0]
        self.assertAlmostEqual(edge["area_m2"],44.09333513455985)
        self.assertAlmostEqual(edge["perimeter_m"],25.57660374152264)
        rect = edge["rectangle"]
        self.assertTrue(rect["approximate"])
        self.assertEqual(rect["width_m"],8)
        self.assertAlmostEqual(rect["area_error_m2"],0.)
        self.assertGreater(rect["perimeter_error_m"],0.)
        self.assertAlmostEqual(edge["k_kg_m3"]*edge["perimeter_m"],
                               edge["model_k_kg_m3"]*rect["perimeter_m"])
        self.assertEqual(edge["model_k_kg_m3"],out["spec"]["airways"][0]["k"])
        self.assertAlmostEqual(edge["r_error_kg_m7"],0.)
        self.assertTrue(any("混用" in tip for tip in out["warnings"]))

    def test_polygon_equal_area_and_perimeter(self):
        out = convert(network("polygon"),dict(K,section_policy="area_perimeter"))
        self.assertEqual(out["status"], "ready_initial")
        rect = out["profiles"][0]["rectangle"]
        self.assertAlmostEqual(rect["area_m2"],8)
        self.assertAlmostEqual(rect["perimeter_m"],10+math.sqrt(68))
        self.assertEqual(out["spec"]["airways"][0]["k"],K["k_kg_m3"])

    def test_settings_and_boundary_injection(self):
        for invalid in ({"fixed_flow_m3s":20}, {"fan_pressure":10}, {"source":" "}, {"source":None},
                        {"k_kg_m3":0}, {"k_kg_m3":True}, {"k_kg_m3":math.inf},
                        {"k_by_id":{"01":0.01}}, {"k_by_id":{"100":0.01}}, {"k_by_route":{"D3":.012}},
                        {"k_by_route":{"D1":math.nan}}, {"section_policy":"unknown"},
                        {"equivalent_rectangle":"true"},
                        {"section_policy":"area_resistance","equivalent_rectangle":False}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                convert(network(),{**K,**invalid})

    def test_source_consistency(self):
        for path, value in (
            (("schema",),"v1"), (("units",),"ft"), (("crs",),""), (("z_datum",)," "),
            (("name",),"教学\t伪字段"), (("design_sha256",),"c"*64),
            (("conditions","routes",0,"profile"),"missing"),
            (("conditions","profiles",0,"height"),5),
            (("conditions","routes",0,"anchor"),[9,8]),
            (("conditions","routes",0,"up"),[1,0,0]),
            (("nodes",0,"id"),True), (("nodes",0,"degree"),3), (("nodes",0,"reachable"),False),
            (("nodes",2,"xyz"),[5,0,0]), (("nodes",1,"xyz"),[4,0,0]), (("nodes",0,"xyz",0),math.inf),
            (("network",0,"end_node"),1), (("network",0,"start_node"),12),
            (("network",0,"length_m"),4), (("network",0,"length_m"),True),
            (("network",1,"from_m"),4.99), (("network",1,"to_m"),9.8),
            (("segments",0,"normal_area_m2"),2), (("segments",0,"end"),[10,0,1]),
            (("segments",0,"to_m"),12), (("segments",0,"length_m"),12),
            (("routes",0,"length_m"),12), (("profiles",0,"true_area_m2"),13),
            (("profiles",0,"points",0,0),-2.1), (("metrics","length_m"),1),
        ):
            data = network()
            parent = data
            for part in path[:-1]:
                parent = parent[part]
            parent[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                convert(data,K)

    def test_corrupt_arc_and_duplicate_links(self):
        data = network("three_center")
        data["profiles"][0]["arcs"][1]["start_rad"] += 0.01
        with self.assertRaises(ValueError):
            convert(data,dict(K,section_policy="area_resistance"))
        data = network()
        data["network"].append(deepcopy(data["network"][0]))
        with self.assertRaises(ValueError):
            convert(data,K)

    def test_optional_source_checks(self):
        for field, key in (("segments","plan_m"), ("segments","dz_m"), ("routes","plan_m")):
            data = network()
            data[field][0][key] = 29
            with self.subTest(field=field,key=key), self.assertRaises(ValueError):
                convert(data,K)
        data = network()
        data["contacts"] = [{"axis":"shared_run"}]
        self.assertEqual(convert(data,K)["status"],"needs_review")
        data["metrics"]["drift_length_m"] = 900
        with self.assertRaises(ValueError):
            convert(data,K)


if __name__ == "__main__":
    unittest.main()
