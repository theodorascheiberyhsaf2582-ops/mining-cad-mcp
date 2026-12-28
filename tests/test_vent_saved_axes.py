"""Read-only tests for native Save As flow direction. All records here are fictitious."""
import base64
import gzip
import hashlib
import json
import math
import struct
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
for skill in ("3dmine-control","ventsim-control","mining-cad","solidcraft-control"):
    sys.path.insert(0,str(ROOT/"skills"/skill/"scripts"))
import vent_bridge as V
import sync_model as M
import sync_returns as R
import mine_mcp
import desk_api


class SavedAxes(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir=Path(temp.name).resolve()/"demo"
        self.initial=self.dir/M.EXPORT["ventsim"]
        self.initial.parent.mkdir(parents=True)
        self.returned=self.dir/"test-return.vsm"
        self.coords={"A":(10,10,840),"B":(50,10,840),"C":(50,40.00036,840)}
        nodes=[dict(id=k,x=x,y=y,z=z) for k,(x,y,z) in self.coords.items()]
        edges=[dict(id=i,name="L"+str(i),width=4,height=3,k=.015,
                    **{"from":a,"to":b}) for i,(a,b) in enumerate([("A","B"),("C","B"),("C","A")],1)]
        edges[0]["fixed_flow_m3s"]=10.
        self.spec=dict(name="TEST",nodes=nodes,airways=edges)
        self.cols=list(dict.fromkeys([*V.ventsim.COLUMNS,*V.EXTRA,"Resistance Type"]))
        initial=self.rows(False)
        self.doc=dict(spec=self.spec,segments=[dict(airway_id=i,airway_name="L"+str(i),guid=r["GUID"],
                    start_node=r["Entry Node"],end_node=r["Exit Node"],width_m=4,height_m=3,k_kg_m3=.015,
                    saved_m3s=None) for i,r in enumerate(initial,1)])
        self.write(self.initial,initial)
        self.saved=self.rows(True)
        self.write(self.returned,self.saved)

    def rows(self,saved):
        points=self.coords.copy()
        if saved:points["C"]=(50,40,840)
        output=[]
        for e in self.spec['airways']:
            i=e['id']
            a,b=e['from'],e['to']
            if i==2 and saved:a,b=b,a
            length=math.dist(points[a],points[b])
            resistance=.015*length*14/(12**3)
            q=10. if saved else 0.
            r={key:"0" for key in self.cols}
            r.update({"Unique No":i,"Branch Name":e["name"],"Entry Node":a,"Exit Node":b,
                      "Length":length,"GUID":"00000000-0012-4000-8000-00000000000"+str(i),
                      "Quantity":q,"QuantityFix":e.get("fixed_flow_m3s",0),"Pressure Branch":-resistance*q*q,
                      "Width":4,"Height":3,"Area":12,"Perimeter":14,"kFactor":.015,
                      "Resistance":resistance,"Resistance Total":resistance if saved else 0.,
                      "Branch Flags":261 if i==1 else 257,"Show Flag":1,"Secondary Layer":1})
            for j,name in enumerate((a,b),1):
                r.update({c+str(j):v for c,v in zip("XYZ",points[name])})
            output.append(r)
        return output

    def write(self,p,rows):
        data=["4.0\tTEST","MAIN\t"+"\t".join(self.cols)+"\t"]
        for r in rows:data.append("\t"+"\t".join(str(r[k]) for k in self.cols))
        p.write_bytes(("\n".join(data+["END\tMAIN","ENDFILE"])+"\n").encode())

    def test_file_signs_and_continuity_do_not_certify_solver(self):
        raw=self.returned.read_bytes()
        check=V.f5_compare(self.spec,self.initial,self.returned)
        self.assertTrue(check["ok"])
        self.assertEqual(check["reversed_airways"],[2])
        self.assertEqual([f["saved_m3s"] for f in check["flows"]],[10.,-10.,10.])
        self.assertEqual(check["flows"][1]["file_quantity_m3s"],10.)
        self.assertLess(check["proof"]["max_node_residual_m3s"],1e-9)
        self.assertFalse(check["native_solver_verified"] or check["convergence_verified"])
        self.assertEqual(raw,self.returned.read_bytes())
        self.assertEqual(V.read(self.returned)[1][1]["Entry Node"],"B")
        with self.assertRaises(ValueError):V.check_geometry(self.spec,self.returned)

    def test_mcp_requires_explicit_initial_and_flows(self):
        p=self.dir/"case.json"
        p.write_text(json.dumps(self.spec),"utf8")
        args=dict(spec=p.name,model=self.returned.name,initial=self.initial.relative_to(self.dir).as_posix())
        for service in ("mine3d","ventsim","mining-cad"):
            server=mine_mcp.Server(self.dir,self.dir.parent/"practice",service)
            if service=="mine3d" and "vent_check" not in server.catalog:continue
            self.assertIn("initial",server.catalog["vent_check"]["inputSchema"]["properties"])
            result=server.call("vent_check",dict(args,flows=True))
            self.assertFalse(result["isError"],str(result["content"])[:140])
            data=result["structuredContent"]
            self.assertEqual(data["reversed_airways"],[2])
            self.assertEqual(data["flows"][1]["saved_m3s"],-10)
            self.assertFalse(data["native_solver_verified"])
            for bad in [args,dict(args,flows=False),dict(args,flows=True,initial="../out.vsm"),
                        dict(args,flows=True,initial=args["model"]),dict(args,flows=True,initial=p.name),
                        dict(spec=p.name,model=self.returned.name,flows=True)]:
                self.assertTrue(server.call("vent_check",dict(bad))["isError"])

    def test_only_genuine_passive_swaps_are_allowed(self):
        for patch in [{"Exit Node":"A"},{"Entry Node":"C","Exit Node":"B"},{"Branch Name":"other"},
                     {"Fan Power":.3},{"X1":50.02},{"Y2":40.06},{"Quantity":-10},
                     {"Quantity":0},{"QuantityFix":10},{"Pressure Fix":2},{"Fan Type":1},
                     {"Calc NVP Pressure":.2},{"shock factor":.2},{"Branch Flags2":1}]:
            with self.subTest(patch=patch):
                rows=deepcopy(self.saved)
                rows[1].update(patch)
                self.write(self.returned,rows)
                with self.assertRaises(ValueError):V.f5_compare(self.spec,self.initial,self.returned)

    def test_fixed_boundary_reversal_rejected(self):
        r=self.saved[0]
        for u,v in (("Entry Node","Exit Node"),("X1","X2"),("Y1","Y2"),("Z1","Z2")):
            r[u],r[v]=r[v],r[u]
        self.write(self.returned,self.saved)
        with self.assertRaises(ValueError):V.f5_compare(self.spec,self.initial,self.returned)

    def test_guid_changed_or_incomplete_result_does_not_pass(self):
        for patch,state in [({"GUID":"00000000-0012-4000-8000-000000000099"},"identity_review"),
                            ({"Quantity":9.7},"flow_mismatch"),({"Pressure Branch":0},"pressure_review"),
                            ({"Resistance Total":15.},"resistance_review")]:
            rows=deepcopy(self.saved);rows[1].update(patch)
            self.write(self.returned,rows)
            result=V.f5_compare(self.spec,self.initial,self.returned)
            self.assertFalse(result["ok"])
            self.assertEqual(result["status"],state)

    def test_sync_round_trip_keeps_original_geometry(self):
        with self.assertRaises(ValueError):V.f5_input(self.spec,self.returned)
        info,rows,geo=V.axis_snapshot(self.spec,self.initial,self.returned,complete=True)
        self.assertEqual(geo["reversed_airways"],[2])
        self.assertEqual([r["Entry Node"] for r in rows],["A","C","C"])
        self.assertAlmostEqual(geo["max_endpoint_error_m"],.00036)
        changes,obs=R._vent(None,{"kind":"network","spec":self.spec},self.dir,self.doc,self.returned)
        self.assertTrue(obs)
        self.assertEqual(changes,{})
        self.assertEqual(self.spec["nodes"][-1]["y"],40.00036)
        self.saved[2]["Y1"]=40.2
        self.write(self.returned,self.saved)
        with self.assertRaises(ValueError):R._vent(None,{"kind":"network","spec":self.spec},self.dir,self.doc,self.returned)

    def test_mixed_new_section_and_native_orientation_needs_separate_fork(self):
        data=self.initial.read_bytes()
        self.saved[0]["Width"]=5.6
        self.write(self.returned,self.saved)
        copy=self.returned.read_bytes()
        with self.assertRaisesRegex(ValueError,"另建方案"):
            R._vent(None,{"kind":"network","spec":self.spec},self.dir,self.doc,self.returned)
        self.assertEqual(self.initial.read_bytes(),data)
        self.assertEqual(self.returned.read_bytes(),copy)

    def test_rounding_is_not_blanket_coordinate_tolerance(self):
        self.assertTrue(R._native_rounded(1002.54998779297,1002.55))
        self.assertTrue(R._native_rounded(-361.007999420166,-361.00813))
        self.assertFalse(R._native_rounded(42.00041,42.))
        self.assertFalse(R._native_rounded(-361.009,-361.00813))
        self.assertFalse(R._native_rounded(423400.0003,423400.))


class Demonstration(unittest.TestCase):
    def test_offline_snapshot_does_not_contain_other_sample(self):
        page=desk_api.html(snapshot={"name":"solo","no":1,"model":{}})
        self.assertNotIn('id="yxPacked"',page)
        self.assertNotIn("function yunxiuViewer(",page)
        main=desk_api.html()
        self.assertEqual(main.count('id="yxPacked"'),1)
        self.assertIn('id="yxLaunch"',main)
        self.assertLess(len(main.encode("utf8")),2*1024*1024)

    def test_desktop_lazy_scene_from_fixed_asset(self):
        page=desk_api.html(desktop=True)
        self.assertLess(len(page.encode("utf-16-le")),2*1024**2)
        self.assertIn('id="yxPacked"></script>',page)
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"unopened"
            for desktop in (True,False):
                api=desk_api.Desk(root,desktop=desktop)
                try:
                    if desktop:self.assertEqual(api.request("case_data",{})["info"]["layout"]["objects"],406)
                    else:
                        with self.assertRaises(ValueError):api.request("case_data",{})
                    with self.assertRaises(ValueError):api.request("case_data",{"source":"../other.json"})
                finally:api.close()
            self.assertFalse(root.exists())

    def test_open_only_the_named_readonly_case(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp).resolve()
            server=mine_mcp.Server(path/"work",path/"practice","mine3d")
            self.addCleanup(lambda:server.desk and server.desk.close())
            result=server.call("open_mining_desk",{"example":"yunxiu"})
            self.assertFalse(result["isError"])
            self.assertTrue(result["structuredContent"]["read_only"])
            self.assertEqual(result["structuredContent"]["example"],"yunxiu")
            for bad in [{"example":"path"},{"example":"yunxiu","road":"R01"},
                        {"example":"yunxiu","session":"X"},{"example":"../case"}]:
                self.assertTrue(server.call("open_mining_desk",bad)["isError"])
            self.assertFalse((path/'work').exists())

    def test_builtin_scene_reconstructs_original_byte_for_byte(self):
        page=desk_api.html()
        self.assertIn('id="yxPacked"></script>', page)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"empty"
            app=desk_api.Desk(root)
            try:
                request=dict(action="case_data",body={})
                buf=bytearray()
                key=None
                while True:
                    part=app.request("project_transfer",request)
                    if key is None:
                        key=part["key"]
                        total=part["bytes"]
                    self.assertEqual((part["offset"],part["key"],part["bytes"]),(len(buf),key,total))
                    chunk=base64.b64decode(part["base64"],validate=True)
                    self.assertTrue(0<len(chunk)<=128*1024)
                    buf.extend(chunk)
                    if len(buf)>=total:break
                    request=dict(key=key,offset=len(buf))
                self.assertEqual(len(buf),total)
                self.assertEqual(hashlib.sha256(buf).hexdigest(),key)
                asset=json.loads(gzip.decompress(buf))
                self.assertFalse(root.exists())
            finally:app.close()
        packed=gzip.decompress(base64.b64decode(asset["glb"],validate=True))
        self.assertEqual(len(packed),asset["length"])
        start=28+struct.unpack_from("<I",packed,12)[0]
        g=json.loads(packed[20:start-8])
        file=bytearray(len(packed))
        file[:start]=packed[:start]
        cursor=start
        for tag,stride in asset["blocks"]:
            views=[g["bufferViews"][a["bufferView"]] for a in g["accessors"] if a["componentType"]==tag]
            total=sum(v["byteLength"] for v in views)
            self.assertEqual(total%stride,0)
            data=bytearray(total)
            for i in range(stride):
                end=cursor+total//stride
                data[i::stride]=packed[cursor:end]
                cursor=end
            n=0
            for v in views:
                p=start+v["byteOffset"];size=v["byteLength"]
                file[p:p+size]=data[n:n+size];n+=size
        self.assertEqual(cursor,len(packed))
        self.assertEqual(hashlib.sha256(file).hexdigest(),asset["sha256"])
        meta=asset['info']
        self.assertEqual(len(g['nodes']),406)
        self.assertEqual(meta['mine']['stope_count'],25)
        self.assertEqual(len(meta['roadList']),11)
        ref=meta['reference']
        self.assertEqual(len(ref['stored_flow']),199)
        self.assertEqual(ref['reversed_airways'],[88,117,146,175])
        for node in g["nodes"]:
            r=node['extras']
            if r.get('q') is not None:
                self.assertLess(abs(ref['stored_flow'][str(r['axis'])]-r['q']),7e-6)
