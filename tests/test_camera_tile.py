from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
for skill in ("3dmine-control", "ventsim-control", "mining-cad", "solidcraft-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

from unittest.mock import patch
import h_session
import native_geometry as geo
import native_cab as cab
import native_scene
import native_return
import native_view

# Mixed and single-payload probes around both 10 km boundaries.
A = ((500010.,2950010.,100.), (499910.,2950050.,100.), (499981.,2949990.,125.))
B = ((500200.,2949820.,100.), (500070.,2949800.,105.), (500112.,2949840.,101.))


def model(case):
    if case=="mixed":
        lines=[geo.String("GRADES",B)]
        meshes=[geo.Mesh("WALL",A,((0,1,2),))]
    else:
        lines=[geo.String("WALL",A), geo.String("GRADES",B)] if case=="strings" else []
        meshes=[geo.Mesh("WALL",A,((0,1,2),)),geo.Mesh("GRADES",B,((0,1,2),))] if case=="meshes" else []
    return geo.Model(lines,meshes,{"WALL":(6,188,150),"GRADES":(226,144,52)},[])


class CameraTile(unittest.TestCase):
    def test_load_order_fits_source_without_shifting_geometry(self):
        for case in ("meshes","strings","mixed"):
            doc=model(case)
            bounds=geo._bounds(doc)
            self.assertEqual(cab.view_origin(bounds),[500000,2940000])
            self.assertEqual(cab.view_origin(bounds,geo._anchor(doc)),[500000,2950000])
            fresh=geo._render(doc)
            old=geo._render(doc,legacy_camera=True)
            self.assertNotEqual(old[cab.PROJECT],fresh[cab.PROJECT])
            for name in set(old)-{cab.PROJECT}:self.assertEqual(fresh[name],old[name])
            for origin in (fresh,old):
                for orient in ("default","iso","front","plan","side"):
                    with self.subTest(case=case,orient=orient):
                        raw,_=h_session._stamped(origin[cab.PROJECT],"m0011223",orient,bounds)
                        s,m,view,*_=native_return._decode(raw)
                        self.assertEqual((s,m),(doc.strings,doc.meshes))
                        self.assertEqual(list(view['target']),[55.,-75.,112.5])
            legacy,_=h_session._stamped(old[cab.PROJECT],"m0011223","iso",bounds,legacy_camera=True)
            self.assertEqual(list(native_return._decode(legacy)[2]['target']),[55.,9925.,112.5])

    def test_copy_preserves_old_iso_orientation(self):
        doc=model("mixed")
        bounds=geo._bounds(doc)
        items=cab.unpack(geo._render(doc)[cab.PROJECT])
        items[cab.CONFIG]=native_scene._orient(bounds,"iso")
        old=cab.pack(items)
        default=h_session._stamped(old,"m0000007","default",bounds)
        iso=h_session._stamped(old,"m0000007","iso",bounds)
        self.assertEqual(default,iso)
        self.assertNotEqual(default,h_session._stamped(old,"m0000007","plan",bounds))

    def test_old_and_new_manifests_strict(self):
        doc=model("mixed")
        for legacy in (True,False):
            with self.subTest(legacy=legacy), TemporaryDirectory() as tmp:
                path=Path(tmp).resolve()
                files=geo._render(doc,legacy_camera=legacy)
                source="1"*64
                def write():
                    for k,v in files.items():(path/k).write_bytes(v)
                    report=geo._summary(source,doc,files,legacy_camera=legacy)
                    (path/geo._MANIFEST).write_bytes(geo._manifest(report))
                    return report
                self.assertEqual(write(),geo._verify(source,doc,path))
                items=cab.unpack(files[cab.PROJECT])
                # Valid numeric camera but neither supported plan. Recomputing the manifest cannot mask it.
                items[cab.CONFIG]=native_scene._orient(geo._bounds(doc),"side")
                files[cab.PROJECT]=cab.pack(items)
                write()
                with self.assertRaises(ValueError):geo._verify(source,doc,path)

    def test_receipt_replay_does_not_substitute_other_rule(self):
        doc=model("mixed")
        result={"baseline_sha256":"b"*64,"native_sha256":"a"*64}
        ref=dict(result,run_id="20261226-142533-000001122334",project="case",scene="design",direction="iso")
        def render(*args,legacy_camera=False):
            package=geo._render(doc,legacy_camera=legacy_camera)[cab.PROJECT]
            return native_view.Render(package,doc,"c"*64,"iso",geo._bounds(doc),{})
        with patch.object(native_view,"render",side_effect=render):
            for legacy in (True,False):
                v=render(legacy_camera=legacy)
                stamped,_=h_session._stamped(v.payload,"m"+ref['run_id'][-7:],"iso",v.bounds,legacy_camera=legacy)
                req=dict(ref,source_sha256=geo._digest(v.payload),copy_sha256=geo._digest(stamped))
                if not legacy:req['camera_rule']='first_vertex'
                self.assertEqual(native_view.replay(Path('case'),result,'design',req).payload,v.payload)
                for wrong in (("first_vertex" if legacy else "centre"),"other"):
                    with self.assertRaises(ValueError):native_view.replay(Path('case'),result,'design',dict(req,camera_rule=wrong))
