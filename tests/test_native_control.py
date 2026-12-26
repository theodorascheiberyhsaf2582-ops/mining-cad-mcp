"""Offline H-control safety, surface topology, evidence and return checks."""
from __future__ import annotations
from pathlib import Path
import json
import struct
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for base in (ROOT, ROOT / "src"):
    path = base / "skills/3dmine-control/scripts"
    if (path / "native_view.py").is_file():
        sys.path.insert(0, str(path))
        break
import h_receipt
import h_session
import native_cab as cab
import native_geometry as geo
import native_project as project
import native_return
import native_roundtrip as returns
import native_surface as surface
import native_view
import project_inputs

HEADER = "3DMine块体模型,旋转角度0.0000\n X,Y,Z,X长度,Y长度,Z长度,SLOT,MAT,CAT,DENS,CU,\n"


class Controller(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.p = self.root / "方案"
        self.p.mkdir()
        self.table = self.p / "centres.txt"
        rows = [f"{x},{y},{z},1,1,1,{x+2*y+4*z+1},{x+1},1,2.7,1.26355,"
                for x in range(2) for y in range(2) for z in range(2)]
        self.table.write_text(HEADER+"\n".join(rows)+"\n",encoding="gb18030")
        self.result = dict(project=self.p.name, baseline_sha256="a"*64,
                           native_sha256="b"*64, ok=True, teaching=True)

    def test_regular_block_geometry(self):
        for filt, expected in (({}, (8,12,24)),({"material":1}, (4,4,16)),
                               ({"material":2,"max_z":0}, (2,1,10))):
            _,m,info = surface.surface(self.table,**filt)
            self.assertEqual((info["count"],info["adjacent_pairs"],info["exposed_quads"]),expected)
            meshes = geo._read_meshes(cab.unpack(geo._render(m)[cab.PROJECT])[cab.MESHES])
            self.assertEqual(meshes,m.meshes)
            # Independent signed-volume check for this synthetic box of unit cells.
            def det(a,b,c):
                return sum(a[i]*(b[(i+1)%3]*c[(i+2)%3]-b[(i+2)%3]*c[(i+1)%3]) for i in range(3))
            terms = [det(*(mesh.vertices[i] for i in face)) for mesh in meshes for face in mesh.faces]
            self.assertEqual(sum(terms)/6,expected[0])
            self.assertEqual(len(terms),expected[-1]*2)
        with patch.object(geo,"_MAX_ITEMS",20), self.assertRaises(ValueError):
            surface.surface(self.table)

    def test_display_name_and_counts(self):
        req = dict(scene="model",run_id="20261226-090000-a12345678901")
        test = lambda name,msg: returns.compare_display(self.table,{"material":2},req,name,msg)
        name,msg = "块体模型_m5678901","命令: dblock 显示块体模型 块体个数4 , 显示 16 个面"
        self.assertTrue(test(name,msg)["ok"])
        self.assertFalse(test(name,msg.replace("16","18"))["ok"])
        for bad,reading in (("块体模型_m1111111",msg),(name,msg+msg),(name,"foo")):
            with self.assertRaises(ValueError):
                test(bad,reading)

    def test_scoped_centroids(self):
        selected = self.root/"回导.txt"
        f = dict(material=2)
        rows = self.table.read_text("gb18030").splitlines()[6:][::-1]
        def write(ls):
            selected.write_text(HEADER+"\n".join(ls)+"\n",encoding="gb18030")
        write(rows)
        self.assertEqual(returns.compare_export(self.table,selected,f)["matched"],4)
        with self.assertRaises(ValueError):
            returns.compare_export(self.table,selected,{})
        adjusted = [r.replace("1.26355","1.2636") for r in rows]
        write(adjusted)
        with self.assertRaises(ValueError):
            returns.compare_export(self.table,selected,f)
        self.assertEqual(returns.compare_export(self.table,selected,f,4)["h_rounded_blocks"],4)
        for invalid in (rows[1:],rows+[rows[0]],[r.replace("2.7","2.8") for r in rows],
                        [r.replace("1.26355","1.2635") for r in rows]):
            write(invalid)
            with self.assertRaises(ValueError):
                returns.compare_export(self.table,selected,f,4)

    def test_only_marker_in_h_temp(self):
        def event(path,action=1,nxt=0):
            b = path.encode("utf-16-le")
            return struct.pack("<III",nxt,action,len(b))+b
        name="m234abcd.3ds"
        hit="project_2\\"+name
        allowed={name}
        self.assertEqual(h_receipt.matched(event(hit.upper(),5),allowed),allowed)
        for path in ("backup\\"+name,"project_0\\test.3ds",name,"project_2\\sub\\"+name):
            self.assertFalse(h_receipt.matched(event(path),allowed))
        for val in (event(hit,2),event(hit,1,1),event(hit)[:-1],event(hit,1,9999)):
            self.assertFalse(h_receipt.matched(val,allowed))

    def test_failed_launch_keeps_work_copy(self):
        m=geo.Model([geo.String("X",((0.,0.,1.),))],[],{"X":(11,22,33)},[])
        raw=geo._render(m)[cab.PROJECT]
        with patch.object(h_session,"executable",side_effect=ValueError("unknown build")), \
             patch.object(h_session,"launch",side_effect=AssertionError("unverified app")):
            state=h_session.work_copy(raw,self.root/project.RUNS,self.result,"design",open_in_3dmine=True)
        self.assertTrue(state["launch_failed"] and state["open_requested"])
        self.assertFalse(state["ok"] or state["app_started"] or state["import_verified"])
        self.assertNotIn("pid",state)
        folder=Path(state["folder"])
        self.assertEqual(json.loads((folder/"回执.json").read_bytes()),state)
        self.assertEqual(h_session.digest(Path(state["copy_path"])),state["copy_sha256"])
        self.assertEqual(native_return._decode(Path(state["copy_path"]).read_bytes())[0],m.strings)

    def test_identity_not_pid_only(self):
        receipt = dict(pid=180,created_filetime="132")
        with patch.object(h_session,"executable",return_value=self.root/"VisualMine.exe"):
            for v, same in (("132",True),("133",False),(None,None),(False,False)):
                with patch.object(h_session,"_created",return_value=v):
                    self.assertIs(h_session.same_process(receipt),same)
            self.assertIsNone(h_session.same_process(dict(pid=180)))

    def test_old_reserved_project_is_untouched(self):
        for name in (project.OUT,project.RUNS):
            other = self.root/name
            other.mkdir()
            (other/"移交基线.json").write_text("{}",encoding="utf8")
            with self.assertRaises(ValueError):
                project.side_root(self.p,name)
            self.assertEqual(len(list(other.iterdir())),1)
            with self.assertRaises(ValueError):
                project_inputs.check_target(other/"next")

    def test_scoped_reopen_uses_actual_returned_coordinates(self):
        rgb={"剖面":(30,156,90)}
        def model(n):
            return geo.Model([geo.String("剖面",((3.,4.,n),(10.,10.,1.)))],[],rgb,[])
        source, returned = model(2.111114),model(2.11111)
        original = geo._render(source)[cab.PROJECT]
        view = native_view.Render(original,source,"a"*64,"side",geo._bounds(source),{})
        saved = self.root/"另存.3dp"
        saved.write_bytes(geo._render(returned)[cab.PROJECT])
        with patch.object(native_view,"render",return_value=view):
            back, record=native_view.rebuild_return(self.p,self.result,"design",None,saved,h_session.digest(saved))
            self.assertEqual(back.model.strings,returned.strings)
            self.assertGreater(record["max_coordinate_delta"],0)
            self.assertFalse(record["original_container_launched"])
            with patch.object(h_session,"executable",side_effect=AssertionError("must stay offline")):
                state=h_session.work_copy(back.payload,self.root/project.RUNS,self.result,"design",
                       direction=back.direction,bounds=back.bounds,reopened_from=record)
            self.assertFalse(state["app_started"])
            req=json.loads((Path(state["folder"])/"请求.json").read_bytes())
            self.assertIs(native_view.replay(self.p,self.result,"design",req),view)
            decoded=native_return._decode(Path(state["copy_path"]).read_bytes())
            self.assertEqual(decoded[0],returned.strings)
            self.assertEqual(decoded[2]["up"],[0.,0.,1.])
            with self.assertRaises(ValueError):
                native_view.rebuild_return(self.p,self.result,"design",None,saved,"a"*64)
            saved.write_bytes(geo._render(model(2.11110))[cab.PROJECT])
            with self.assertRaises(ValueError):
                native_view.rebuild_return(self.p,self.result,"design",None,saved,h_session.digest(saved))


if __name__ == "__main__":
    main(verbosity=2)
