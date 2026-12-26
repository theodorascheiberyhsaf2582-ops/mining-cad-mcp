"""Independent model, placement, provenance, geometry and SC return tests. No installed GUI required."""
import copy
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

BASE=Path(__file__).resolve().parents[1]
if (BASE/"src/skills").is_dir():BASE=BASE/"src"
sys.path.insert(0,str(BASE/"skills/3dmine-control/scripts"))
import mine_link as link
import shared_model as shared
import solid_return
import vent_placement as source
import native_geometry as ng
assembly=link.mod("drift_assembly")
ds=link.mod("drift_solid")


def box():
    return dict(name="测试风路",nodes=[dict(id="A",x=510000,y=2960000,z=181),
                dict(id="B",x=510003,y=2960004,z=181),
                dict(id="C",x=510003,y=2960004,z=169)],
                airways=[{"id":5,"from":"A","to":"B","width":4,"height":2,"name":"平巷","k":.01},
                         {"id":40,"from":"B","to":"C","width":3,"height":2,"name":"井筒","k":.02}])


def placement():
    return dict(schema="mine-vent-placement/1",axes="ENZ",units="m",crs="local",
                z_datum="datum",source="synthetic",teaching=True,axis_position="centre",
                up=[0,0,1],up_by_id={"40":[0,1,0]})


def build(spec=None,config=None):
    return source.from_network(spec or box(),config or placement(),"a"*64,"b"*64)


def zipdoc(params=None,**options):
    stream=io.BytesIO()
    value=dict(name="测试",format="solidcraft/101",units="mm",features=[],
               params=[dict(name=k,unit="mm",model=False,expr=v) for k,v in
                       (params or {"Length_S0001":"5000","Length_S0002":"12000"}).items()])
    value.update(options)
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("document.json",json.dumps(value))
    return stream.getvalue()


def fixture():
    return dict(source_kind="report_drifts",verified=True,segments=[
        dict(body="S0001",length_parameter="Length_S0001",segment=1,route="A",axis_layer="AL",
             airway_id=5,start_node="A",end_node="B",length_m=5,start_m=[0,0,0],end_m=[3,4,0]),
        dict(body="S0002",length_parameter="Length_S0002",segment=1,route="B",axis_layer="BL",
             airway_id=40,start_node="B",end_node="C",length_m=12,start_m=[3,4,0],end_m=[3,4,-12])])


class SharedModels(unittest.TestCase):
    def test_sparse_ids_and_downwards_axis(self):
        doc,net,dxf=build()
        self.assertEqual([r['route'] for r in doc['routes']],['V5','V40'])
        self.assertEqual(net['metrics']['total_length_m'],17)
        self.assertEqual(net['metrics']['cycles'],0)
        self.assertIn(b'AX_V40',dxf)
        self.assertEqual(doc['segments'][-1]['u_axis'],[-1,0,0])
        self.assertEqual(doc['segments'][1]['prism_m3'],72)
        self.assertEqual(doc['conditions']['routes'][1]['anchor'],[0,1])

    def test_orientation_not_assumed(self):
        for wrong in [dict(up_by_id={}),dict(axis_position="auto"),dict(z_datum=" "),dict(axes="NEZ"),
                      dict(units="mm"),dict(source=""),dict(teaching=1),dict(infer_up=True),
                      dict(up_by_id={"44":[0,1,0]}),dict(up=[False,1,0]),dict(up=[0,0,math.nan])]:
            with self.subTest(wrong=wrong),self.assertRaises(ValueError):build(config=placement()|wrong)

    def test_order_by_airway(self):
        spec=box()
        spec["airways"].reverse()
        doc,net,dxf=build(spec)
        self.assertEqual(build()[2],dxf)
        self.assertEqual(net['airways'][0]['id'],5)

    def test_floor_anchor_and_local_shift(self):
        d,net,_=build(config=placement()|{"axis_position":"floor_centre"})
        commands,idx=assembly.plan(d,[("V5",1),("V40",1)])
        self.assertEqual(d["conditions"]["routes"][0]["anchor"],[0,0])
        self.assertEqual(idx["origin_m"],[510001.5,2960002.,175.])
        self.assertTrue(all(x["params"]["operation"]=="new" for x in commands["commands"]
                            if x["command"]=="solid.extrude"))
        for i,s in enumerate(d['segments']):
            mat=idx["items"][i]["local_to_assembly_mm"]
            point=assembly._point(mat,[0,0,s["length_m"]*1000])
            self.assertLess(math.dist([x+y/1000 for x,y in zip(idx["origin_m"],point)],s["end"]),1e-7)

    def test_axis_section_and_mesh_from_cab(self):
        d,net,dxf=build()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'shared';out.mkdir()
            (out/'source.dxf').write_bytes(dxf)
            ng.build(out/'source.dxf',out/'mine')
            axes,meshes=shared._mine_files(root)
            for route,segment in zip(d['routes'],d['segments']):
                t,x=ds._prepare(d,route["route"],1)
                self.assertLess(shared._mine_segment(axes,meshes,route,segment,t),1e-6)
            seg=copy.deepcopy(d['segments'][1]);seg['end'][2]+=1
            with self.assertRaises(ValueError):shared._mine_segment(axes,meshes,d['routes'][1],seg,t)
            meshes[d['routes'][1]['solid_layer']].clear()
            with self.assertRaises(ValueError):shared._mine_segment(axes,meshes,d['routes'][1],d['segments'][1],t)

    def test_missing_cli_never_passes(self):
        d,_,_=build()
        with tempfile.TemporaryDirectory() as tmp,mock.patch.object(ds,"_engine",return_value=(None,"test")):
            root=Path(tmp)/'result'
            x=assembly.build(d,[("V5",1)],root)
            self.assertFalse(x["verified"])
            self.assertEqual(x["verified_count"],0)
            self.assertFalse((root/'mine.sc').exists())
            with self.assertRaises(FileExistsError):assembly.build(d,[("V5",1)],root)
        with self.assertRaises(ValueError):assembly.plan(d,[("V5",1),("V5",1)])

    def test_unsafe_matrix(self):
        d,_,_=build()
        d['segments'][0]['v_axis']=[0,0,-1]
        with self.assertRaises(ValueError):assembly.plan(d,[("V5",1)])

    def test_ambiguous_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            for options in ({},{"project":"a","source_batch":"b"},{"project":"a"},{"source_batch":"b"}):
                with self.assertRaises(ValueError):shared.build(Path(tmp),"bad","a"*64,**options)
            self.assertFalse((Path(tmp)/'联合建模').exists())

    def test_exercise_without_any_vendor(self):
        vent=link.mod("vent_bridge")
        with tempfile.TemporaryDirectory() as tmp,mock.patch.object(ds,"_engine",return_value=(None,"offline")), \
             mock.patch.object(vent,"template",side_effect=vent.VError("未安装")):
            root=Path(tmp)
            receipt=shared.practice(root,"练习")
            data=shared.inspect(root,"练习",receipt["sha256"],airway_id=4)
            self.assertEqual(data["verified_count"],0)
            self.assertEqual(data["flow_source"],"independent")
            self.assertFalse(data["native_solver_verified"])
            self.assertAlmostEqual(data["segments"][0]["independent_m3s"],20/3)
            self.assertEqual(len(list(root.rglob("*.3dp"))),1)
            for ext in ("sc","step","vsm"):self.assertFalse(list(root.rglob("*."+ext)))
            with self.assertRaises(ValueError):shared.practice(root,"练习")

    def test_html_binding(self):
        s=(BASE/'skills/3dmine-control/scripts/shared_view.html').read_text('utf8')
        self.assertEqual(s.count("__SHARED_MODEL__"),1)
        self.assertNotIn("innerHTML",s)
        self.assertNotIn("https://",s)
        self.assertIn("default-src 'none'",s)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            shared._export(p,{"segments":[],"name":"</script><script>alert(1)</script>"})
            out=(p/'index.html').read_text('utf8')
            self.assertNotIn("</script><script>",out)
            self.assertIn(r"\u003c/script",out)

class ReturnChecks(unittest.TestCase):
    def check(self,x="5000",y="12000",doc=None):
        return solid_return.changes(doc or fixture(),zipdoc(),
               zipdoc({"Length_S0001":x,"Length_S0002":y},name="另存副本"))
    def test_identical_return(self):
        r=self.check()
        self.assertFalse(r["can_rebuild"])
        self.assertEqual(r["changed_count"],0)
        self.assertIn("无需另建",r["note"])
    def test_end_length_and_units(self):
        r=self.check(y="14500 mm")
        self.assertTrue(r["can_rebuild"])
        self.assertEqual(r["changes"][0]["after_end_m"],[3,4,-14.5])
        self.assertEqual(r["changes"][0]["airway_id"],40)
        self.assertFalse(r["production_approval"])
        self.assertFalse(r["native_solver_verified"])
    def test_shared_nodes_blocked(self):
        r=self.check(x="7000")
        self.assertFalse(r['can_rebuild'])
        self.assertIn("共用节点",str(r['blockers']))
        self.assertIn("不能另建",r["note"])
    def test_new_intersection_blocked(self):
        doc=fixture()
        doc["segments"][0].update(start_node="U",end_node="V",start_m=[1,4,-13],end_m=[6,4,-13])
        r=self.check(y="15000",doc=doc)
        self.assertFalse(r['can_rebuild'])
        self.assertIn("交点",str(r['blockers']))
    def test_only_original_report(self):
        for fields in [dict(verified=False),dict(source_kind="explicit_rectangular_network"),
                       dict(source_kind="solidcraft_revision")]:
            self.assertFalse(self.check(y="14000",doc=fixture()|fields)["can_rebuild"])
    def test_formula_nonpositive_and_unit(self):
        for invalid in ("-1","1/0","1m","1 cm","nan","0","1e300","1+4","4mm + 2mm",""):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):self.check(y=invalid)
    def test_tampered_sketch(self):
        for corrupt in (b"x",zipdoc(features=[{"a":"test"}]),zipdoc(units="m"),zipdoc(format="other"),
                        zipdoc({"Length_S0002":"20"})):
            with self.assertRaises(ValueError):solid_return.changes(fixture(),zipdoc(),corrupt)
