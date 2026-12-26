"""Supplement a synthetic report with exact drift axes. No user documents or native UI."""
from copy import deepcopy
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from docx import Document

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / "src/skills").is_dir():
    ROOT = ROOT / "src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control", "hintcad-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

import air_conditions as form
import desk_api as api
import desk_linxi
import mine_link as L
import mine_mcp
import report_chain
import sync_air as air
import sync_geometry as G
import sync_model as M
import sync_scenarios as C
import sync_store as S


class Supplement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name).resolve()/"sample"
        vent = L.mod("vent_bridge")
        for stub in (patch.object(vent, "template", side_effect=vent.VError("offline")),
                     patch.object(L.mod("drift_solid"), "_engine", return_value=(None, "offline"))):
            stub.start()
            cls.addClassCleanup(stub.stop)
        embedded = desk_linxi.create(cls.work)
        args = dict(project="矿区", report=embedded["combined"], combined=True, drifts=embedded["drifts"],
                    systems=embedded["systems"], vent_settings=embedded["vent_settings"], batch="套件")
        plan = report_chain.preview(cls.work, **args)
        built = report_chain.build(cls.work, dict(args, input_sha256=plan["input_sha256"]))
        original = S.create(cls.work, "源", batch="套件", expected_sha256=built["linked"]["sha256"])
        cls.pair = dict(session="源", revision=original["revision"])
        cls.head = S._record(cls.work/S.ROOT/"源")
        cls.raw_model = S.version(cls.work/S.ROOT/"源", cls.head)[1]
        cls.file = air.template(cls.work, **cls.pair, example="linxi")["file"]
        cls.plan = air.preview(cls.work, **cls.pair, file=cls.file)
        cls.args = dict(cls.pair, file=cls.file, preview_sha256=cls.plan["preview_sha256"])
        cls.raw = (cls.work/cls.file).read_bytes()
        cls.phys = air.fork(cls.work, **cls.args, new_session="实体", variant="physical")
        cls.wind = air.fork(cls.work, **cls.args, new_session="通风", variant="air")

    def edited(self, changes=(), file="编辑.docx"):
        path = self.work/file
        d = Document(io.BytesIO(self.raw))
        for t, i, j, value in changes:
            d.tables[t-1].cell(i-1, j-1).text = value
        d.save(path)
        return file

    def test_ring_volume_and_supplemented_air_do_not_charge_external(self):
        import sync_quantities as q
        a=q.review(self.work,**self.pair)
        self.assertEqual(a['summary']['gross_m3'],1800.)
        self.assertEqual(a['summary']['union_m3'],1737.)
        self.assertEqual(a['summary']['pairs'],7)
        self.assertAlmostEqual(a['summary']['deduction_m3'],63.)
        self.assertEqual(a['summary']['length_m'],150.)
        self.assertFalse(a["production_approval"])
        p=q.review(self.work,self.phys['session'],self.phys['revision'])
        w=q.review(self.work,self.wind['session'],self.wind['revision'],solidcraft=True)
        self.assertEqual(w["solidcraft"]["state"],"unconfirmed")
        self.assertEqual([r["id"] for r in w["excluded"]],[17])
        self.assertEqual(w["summary"]["excluded_length_m"],130.)
        self.assertEqual(w["summary"]["length_m"],620.)
        self.assertEqual(w["summary"]["union_m3"],7314.)
        self.assertEqual(p["summary"]["union_m3"],w["summary"]["union_m3"])
        self.assertEqual(p["summary"]["excluded_length_m"],0.)
        self.assertEqual(w["summary"]["pairs"],14)
        self.assertTrue(all("mesh" in x for x in w["overlaps"]))
        self.assertEqual(q.page(w,view="overlaps",airway_id=6)["count"],2)
        self.assertEqual(q.page(w,view="segments",offset=15)["count"],16)
        for options in (dict(view="segments",airway_id=17),dict(view="wrong"),dict(view="summary",offset=1),
                        dict(view="segments",limit=True),dict(view="overlaps",offset=100)):
            with self.assertRaises(ValueError):
                q.page(w,**options)

    def test_supplement_and_native_preview_use_matching_solids(self):
        for variant in ('physical','air'):
            q=self.plan['projections'][variant]['quantity']
            self.assertEqual((q['basis'],q['verified'],q['union_m3']),('design_dxf',True,7314.))
        self.assertEqual(self.plan['projections']['air']['quantity']['skipped'],[17])
        changes=[dict(airway_id=6,field="width_m",value=4.5)]
        args=(self.work,self.wind["session"],self.wind["revision"])
        p=C.preview(*args,changes)
        self.assertEqual(p["quantity_basis"],["native_3dp","design_dxf"])
        both=C.fork(*args,"计量加宽",changes=changes,preview_sha256=p["preview_sha256"])
        saved=C.compare(*args,other_session=both["session"],other_revision=both["revision"])
        self.assertEqual(saved["quantity_basis"],["native_3dp","native_3dp"])
        for k in ("gross_m3","deduction_m3","union_m3","pairs"):
            self.assertEqual(p["summary"][k],saved["summary"][k])
        self.assertEqual(saved["summary"]["union_m3"],dict(before=7314.,after=7351.5,delta=37.5))
        self.assertEqual(saved["summary"]["deduction_m3"]["delta"],0.)
        self.assertEqual(saved["summary"]["pairs"]["after"],14)
        self.assertEqual(saved['summary']['quantity'],1)
        row,=[r for r in saved["changes"] if "quantity" in r["groups"]]
        self.assertEqual(row["airway_id"],6)
        self.assertAlmostEqual(row["fields"]["allocated_m3"]["delta"],37.5)
        self.assertNotIn("per_segment",q)

    def test_native_readback_blocks_changed_per_segment_without_publishing(self):
        import sync_quantities as q
        args=(self.work,self.phys["session"],self.phys["revision"])
        changes=[dict(airway_id=6,field="width_m",value=4.5)]
        p=C.preview(*args,changes)
        self.assertEqual(self.phys["metrics"]["quantity"]["basis"],"native_3dp")
        original=q.balance
        def wrong(*a,**kw):
            data=original(*a,**kw)
            if kw.get("path"):
                rows=data["per_segment"]
                rows[6]["allocated_m3"]+=1.
                rows[5]["allocated_m3"]-=1.
            return data
        with patch.object(q,"balance",side_effect=wrong), self.assertRaisesRegex(ValueError,"分段体积"):
            C.fork(*args,"不应发布",changes=changes,preview_sha256=p["preview_sha256"])
        self.assertFalse((self.work/S.ROOT/"不应发布").exists())
        self.assertTrue(S.audit(self.work,args[1])["clean"])

    def test_quantity_version_drift_and_dirty_geometry(self):
        import sync_quantities as q
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp).resolve()/"work"
            name=self.pair["session"]
            orig=self.work/S.ROOT/name
            dest=work/S.ROOT/name
            shutil.copytree(orig,dest)
            with self.assertRaises(ValueError):
                q.review(work,name,"1"*64)
            with self.assertRaises(ValueError):
                q.review(work,**self.pair,revision_no=True)
            with self.assertRaises(ValueError):
                q.review(work,**self.pair,solidcraft="yes")
            p=dest/S.WORK/M.NAMES["strings"]
            initial=p.read_bytes()
            p.write_bytes(initial+b"saved")
            with self.assertRaises(ValueError):
                q.review(work,**self.pair)
            self.assertEqual(p.read_bytes(),initial+b"saved")
            p.write_bytes(initial)
            root,doc=S.version(dest,S._record(dest))
            path=root/doc["files"]["3dmine"]
            old=path.read_bytes()
            def corrupt(*args):
                path.write_bytes(old+b"different")
                return {"state":"not_requested"}
            with patch.object(q,"_proof",side_effect=corrupt),self.assertRaises(ValueError):
                q.review(work,**self.pair)
            with self.assertRaises(ValueError):
                q.review(work,**self.pair)

    def test_node_filter_includes_only_shared_ends_and_keeps_the_full_signature(self):
        server=mine_mcp.Server(self.work,self.work.parent/"练习","mining-cad")
        opts=dict(self.pair,view="overlaps",node="4",limit=1)
        def query(**kw):
            result=server.call("sync_quantities",dict(opts,**kw))
            self.assertFalse(result["isError"])
            return result["structuredContent"]
        first=query()
        self.assertEqual(first["count"],2)
        second=query(offset=first["next_offset"])
        self.assertEqual(first["quantity_sha256"],second["quantity_sha256"])
        self.assertEqual([r["items"][0]["ids"] for r in [first,second]],[[1,8],[2,8]])
        self.assertEqual(query(airway_id=2)["count"],1)
        self.assertEqual(query(view="segments")["count"],3)
        self.assertEqual(query(view="multi")["count"],0)
        for kw in [dict(node="04"),dict(view="summary"),dict(view="contacts"),dict(node=4)]:
            self.assertTrue(server.call("sync_quantities",dict(opts,**kw))["isError"])

    def test_mcp_quantity_and_pinned_bundle(self):
        import desk_quantities
        import sync_quantities as q
        import hashlib
        import json
        server=mine_mcp.Server(self.work,self.work.parent/"练习","mining-cad")
        desktop=api.Desk(self.work)
        self.addCleanup(desktop.close)
        result=server.call("sync_quantities",dict(self.pair,limit=1,view="overlaps"))
        self.assertFalse(result["isError"])
        page=result["structuredContent"]
        self.assertEqual((page["count"],page["next_offset"]),(7,1))
        self.assertNotIn("mesh",page["items"][0])
        data=desktop.request("quantities",dict(self.pair))
        self.assertEqual(page["quantity_sha256"],data['quantity_sha256'])
        invalid=dict(self.pair,quantity_sha256="0"*64)
        with self.assertRaises(ValueError):
            desktop.request("quantity_export",invalid)
        with self.assertRaises(ValueError):
            desktop.request("quantities",dict(self.pair,folder=".."))
        correct=dict(self.pair,quantity_sha256=page["quantity_sha256"])
        with self.assertRaises(ValueError):
            desktop.request("quantity_export",dict(correct,solidcraft=True))
        out=server.call("sync_quantity_report",correct)
        self.assertFalse(out["isError"])
        files=out["structuredContent"]
        home=Path(files["index"]).parent
        self.assertEqual(len(files["files"]),8)
        self.assertEqual(S.tree(home),files["files"])
        pack=json.loads(Path(files["manifest"]).read_bytes())
        self.assertFalse(pack["production_approval"])
        for k,v in pack["files"].items():
            self.assertEqual(hashlib.sha256((home/k).read_bytes()).hexdigest(),v)
        self.assertNotIn(str(self.work),Path(files["index"]).read_text("utf8"))
        self.assertTrue(S.audit(self.work,self.pair["session"])["clean"])
        changed=deepcopy(data)
        changed["rows"][0]["gross_m3"]+=1
        with self.assertRaises(ValueError):
            desk_quantities.export(self.work,changed,page["quantity_sha256"])
        changed["rows"][0]["name"]="=1+1"
        changed["source"]["session"]="</script><img src=x>"
        self.assertNotIn("</script><img src=x>",desk_quantities.render(changed).decode("utf8"))
        self.assertIn("'=1+1",desk_quantities.tables(changed)["分段计量.csv"].decode("utf-8-sig"))

    def test_verified_report_to_closed_views(self):
        a, b = self.phys, self.wind
        self.assertEqual(self.plan["state"], "ready")
        self.assertTrue(self.plan["linxi_ready"])
        self.assertEqual(len(self.plan["terminals"]), 5)
        self.assertEqual(self.plan["surface_elevation_m"], 150)
        self.assertEqual(self.plan["external_ids"], [17])
        self.assertEqual(self.plan["retained"], 8)
        self.assertFalse(self.plan["production_approval"] or self.plan["native_solver_verified"])
        self.assertEqual(a["flow_source"], "none")
        self.assertEqual(b["flow_source"], "independent")
        self.assertEqual(a["metrics"]["total_length_m"], 620.)
        self.assertEqual(b["metrics"]["total_length_m"], 750.)
        self.assertEqual(b["metrics"]["physical_length_m"], 620.)
        self.assertEqual(b["metrics"]["external_length_m"], 130.)
        self.assertEqual([i["metrics"]["cycles"] for i in (a,b)], [3,4])
        self.assertEqual(a["air_family"], b["air_family"])
        self.assertNotEqual(a["source_sha256"], b["source_sha256"])
        for name in ("源", "实体", "通风"):
            self.assertTrue(S.audit(self.work, name)["clean"])
        self.assertEqual(S._record(self.work/S.ROOT/"源"), self.head)
        self.assertEqual((self.work/self.file).read_bytes(), self.raw)
        rows = b["model"]["segments"]
        self.assertEqual(rows[-1]["role"], "external")
        self.assertEqual([s["source_route"] for s in rows[:8]], ["ACCESS"]*4+["D1","D2","D3","D4"])
        self.assertAlmostEqual(sum(s["independent_m3s"] for s in rows[4:8]), 24.)
        self.assertLess(self.plan["independent_check"]["max_flow_residual_m3s"], 1.e-8)

    def test_static_tables_only_and_original_revision_required(self):
        for changes in [[(1,3,2,"0"*64)], [(1,2,2,"其他")], [(5,3,7,".015")], [(6,4,2,"50")],
                        [(4,2,2,"=6*4")], [(2,2,2,"NaN")], [(2,2,2,"1e999")], [(4,2,3,"")],
                        [(1,10,2,"")], [(1,11,2,"")], [(2,2,2,"1,234")], [(3,2,3,"推定")]]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                air.preview(self.work, **self.pair, file=self.edited(changes))
        blank = air.template(self.work, **self.pair)["file"]
        self.assertTrue((self.work/blank).is_file())
        with self.assertRaisesRegex(ValueError, "补充依据"):
            air.preview(self.work, **self.pair, file=blank)
        surface = air.preview(self.work, **self.pair, file=self.edited([(1,10,2,""), (1,11,2,"")]))
        self.assertIsNone(surface["surface_elevation_m"])
        self.assertTrue(any("模板值" in x for x in surface["warnings"]))

    def test_reject_macros_external_links_revisions_and_fields(self):
        for variant in ("macro", "external", "field", "revision", "merged", "hidden", "malformed", "hyphen", "ptab", "strike"):
            with self.subTest(variant=variant):
                f = self.work/"bad.docx"
                with zipfile.ZipFile(io.BytesIO(self.raw)) as src, zipfile.ZipFile(f, "w") as dst:
                    for n in src.namelist():
                        content = src.read(n)
                        if n == "word/document.xml":
                            tag = {"field": "<w:fldChar/>", "revision": "<w:del/>", "merged":"<w:gridSpan/>",
                                   "hidden":"<w:vanish/>", "malformed":"<invalid", "hyphen":"<w:noBreakHyphen/>",
                                   "ptab":"<w:ptab/>","strike":"<w:strike/>"}.get(variant, "")
                            content = content.replace(b"<w:body>", b"<w:body>"+tag.encode())
                        if variant == "external" and n == "_rels/.rels":
                            content = content.replace(b"<Relationship ", b'<Relationship TargetMode="External" ', 1)
                        dst.writestr(n, content)
                    if variant == "macro":
                        dst.writestr("word/vbaProject.bin", b"not-a-macro")
                with self.assertRaises(ValueError):
                    air.preview(self.work, **self.pair, file=f.name)

    def test_invalid_graph_directions_and_boundaries(self):
        for change in [(3,2,1,"1"), (3,2,5,"ZZ"), (3,2,5,"6"), (3,6,10,"0"), (3,2,6,"-1"),
                       (3,2,8,"0"), (3,3,4,"6"), (3,7,4,"R100"), (3,2,5,"R110"),
                       (4,2,1,"77"), (4,2,2,"0"), (4,2,2,"-12"), (2,2,2,"36542960")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                air.preview(self.work, **self.pair, file=self.edited([change]))

    def test_wrong_project_or_unsupported_section_not_converted(self):
        doc = deepcopy(self.raw_model)
        for flag, bad in [("shape","three_center"), ("equivalent",True),
                          ("section_xy_mm",[[0,0],[1,0],[1,1],[0,1]])]:
            wrong = deepcopy(doc)
            wrong["segments"][0][flag] = bad
            with self.assertRaises(ValueError):
                air._position(wrong)
        base = S.source(self.work/S.ROOT/"源", self.head)[1]
        self.assertFalse(air._linxi(dict(base, teaching=False), doc))
        doc["spec"]["nodes"][1]["x"] += 1
        self.assertFalse(air._linxi(base, doc))
        with self.assertRaises(ValueError):
            air.template(self.work, "实体", self.phys["revision"], example="linxi")

    def test_stale_preview_duplicate_session_and_wrong_revision(self):
        changed = self.edited([(1,8,2,"另一个方案"), (4,2,2,"23.5")])
        for opt in [dict(file=changed), dict(preview_sha256="0"*64), dict(revision="0"*64),
                    dict(variant="each"), dict(file="../试验.docx"), dict(file="缺失.docx")]:
            with self.subTest(options=opt), self.assertRaises(ValueError):
                air.fork(self.work, **{**self.args, "new_session":"禁止", "variant":"physical", **opt})
            self.assertFalse((self.work/S.ROOT/"禁止").exists())
        with self.assertRaises(ValueError):
            air.fork(self.work, **self.args, new_session="通风", variant="air")

    def test_race_in_final_build_does_not_publish(self):
        f = self.work/"复核.docx"
        f.write_bytes(self.raw)
        preview = air.preview(self.work, **self.pair, file=f.name)
        original = M.make
        def replace(*args, **kwargs):
            result = original(*args, **kwargs)
            f.write_bytes(f.read_bytes()+b" ")
            return result
        with patch.object(M, "make", side_effect=replace), self.assertRaisesRegex(ValueError, "变化"):
            air.fork(self.work, **self.pair, new_session="中途", file=f.name, variant="physical",
                     preview_sha256=preview["preview_sha256"])
        self.assertFalse((self.work/S.ROOT/"中途").exists())
        self.assertTrue(S.audit(self.work, "源")["clean"])

    def test_source_basis_pairs_only_and_geometry_goes_both_ways(self):
        def fork(r, name, field, value):
            changes = [dict(airway_id=6, field=field, value=value)]
            p = C.preview(self.work, r["session"], r["revision"], changes)
            return C.fork(self.work, r["session"], r["revision"], name, changes=changes, preview_sha256=p["preview_sha256"])
        widened = fork(self.phys, "加宽", "width_m", 4.5)
        blocked = fork(self.wind, "增阻", "k_kg_m3", .048)
        def transfer(a,b,name):
            args = (self.work, a["session"], a["revision"], b["session"], b["revision"])
            result = G.preview(*args)
            self.assertEqual((result["shared_axes"], result["shared_nodes"]), (16,14))
            self.assertEqual(result["geometry_ids"], [6])
            self.assertAlmostEqual(result["comparison"]["summary"]["union_m3"]["delta"],37.5)
            self.assertEqual(result["retained_friction"], [6])
            self.assertEqual(result["target_only"]+result["source_only"], [17])
            return G.fork(*args, new_session=name, preview_sha256=result["preview_sha256"])
        both = transfer(widened, blocked, "增阻后加宽")
        back = transfer(both, self.phys, "回传")
        for item, width, k, q in [(self.wind,4,.012,4.720704), (blocked,4,.048,4.055147), (both,4.5,.048,4.238638),
                                   (back,4.5,.012,None)]:
            row = item["model"]["segments"][5]
            self.assertEqual((row["width_m"], row["k_kg_m3"]), (width,k))
            if q is not None:
                self.assertAlmostEqual(row["independent_m3s"], q, places=5)
            else:
                self.assertIsNone(row["independent_m3s"])
                self.assertEqual(item["metrics"]["external_airways"], 0)
        a = S.source(self.work/S.ROOT/"通风", S._record(self.work/S.ROOT/"通风"))[1]
        b = S.source(self.work/S.ROOT/"实体", S._record(self.work/S.ROOT/"实体"))[1]
        bad = deepcopy(a)
        bad["report_air"]["file_sha256"] = "5"*64
        bad["pin"] = air._pin(bad)
        with self.assertRaises(ValueError):
            G._aligned(bad, b)

    def test_external_parameters_never_enter_physical_comparison(self):
        changes = [dict(airway_id=17,field="width_m",value=6)]
        result = C.preview(self.work, "通风", self.wind["revision"], changes)
        self.assertEqual(result["summary"]["external_ids"], [17])
        self.assertEqual(result["summary"]["length_m"]["after"], 620.)
        self.assertEqual(result["summary"]["prism_m3"]["delta"], 0.)
        self.assertEqual(result["summary"]["prism_m3"]["before"], 7440.)
        self.assertEqual(result["changes"][-1]["role"], "external")
        self.assertEqual(result["summary"]["union_m3"]["delta"],0.)

    def test_archived_values_recompute_on_each_version(self):
        import wind_lab
        reference = wind_lab.archive()
        self.assertEqual(reference["schema"], "linxi-f5/1")
        self.assertTrue(reference["teaching"])
        self.assertEqual([p["case"] for p in reference["sources"]], list("BCD"))
        self.assertEqual(len({p["vsm_sha256"] for p in reference["sources"]}), 3)
        self.assertEqual(len(reference["rows"]), 17)
        for j, entry in enumerate(reference["sources"]):
            seg = self.wind["model"]["segments"]
            if j:
                patch = [dict(airway_id=6,field="k_kg_m3",value=.048)]
                if j == 2:
                    patch.append(dict(airway_id=6,field="width_m",value=4.5))
                plan = C.preview(self.work, self.wind["session"], self.wind["revision"], patch)
                child = C.fork(self.work, self.wind["session"], self.wind["revision"], "重建"+entry["case"],
                               changes=patch, preview_sha256=plan["preview_sha256"])
                seg = child["model"]["segments"]
            sums = {node:0. for node in reference["nodes"]}
            error = 0.
            self.assertEqual(len(seg),len(reference["rows"]))
            for original, actual in zip(reference["rows"], seg):
                width, k, saved, independent = original["series"][j]
                self.assertEqual((original["id"], original["u"], original["v"], original["role"]),
                                 (actual["airway_id"], actual["start_node"], actual["end_node"], actual["role"]))
                self.assertEqual((width, original["height"], original["length"], k),
                                 (actual["width_m"],actual["height_m"],actual["length_m"],actual["k_kg_m3"]))
                for key, xyz in [("u",actual["start_m"]), ("v",actual["end_m"])]:
                    self.assertEqual([xyz[0]-36543000,xyz[2]],reference["nodes"][original[key]])
                self.assertAlmostEqual(independent,actual["independent_m3s"],places=9)
                error=max(error,abs(independent-saved))
                sums[original["u"]]-=saved
                sums[original["v"]]+=saved
            self.assertLess(max(map(abs,sums.values())),1.e-9)
            self.assertAlmostEqual(error,entry["max_delta"],places=12)
            self.assertLess(error,1.e-7)
        b,c,d=reference["rows"][5]["series"]
        self.assertLess(c[2],d[2])
        self.assertLess(d[2],b[2])
        self.assertLess(d[2]/d[0],c[2]/c[0])

    def test_archive_is_read_only_in_all_workbench_modes(self):
        import wind_lab
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)/"unused"
            for service in ["mine3d","mining-cad"]:
                server=mine_mcp.Server(work,Path(tmp)/"other",service)
                args=dict(example="linxi_air")
                for idx in (None,1,17):
                    req=dict(args,airway_id=idx) if idx else args
                    data=server.call("open_mining_desk",req)["structuredContent"]
                    self.assertEqual(data["airway_id"],idx or 6)
                    self.assertTrue(data["archive_only"] and data["read_only"])
                for invalid in [dict(airway_id=0),dict(airway_id=18),dict(project="源"),dict(road="试验"),dict(session="源")]:
                    self.assertTrue(server.call("open_mining_desk",dict(args,**invalid))["isError"])
                self.assertFalse(work.exists())
        for page in [api.html(),api.html(desktop=True),wind_lab.standalone()]:
            self.assertEqual(page.count('id="linxiWindData"'),1)
            self.assertIn('window.LinxiWind=',page)
            self.assertIn('4.7207042869376',page)
            self.assertNotIn('{{WIND_',page)
            self.assertIn("connect-src 'none'",page)
        self.assertNotIn("linxiWindData",api.html(snapshot=dict(name="试验")))
        with patch.object(wind_lab,"PIN","0"*64),self.assertRaises(ValueError):
            wind_lab.archive()

    def test_tool_paging_and_desktop_boundaries(self):
        server = mine_mcp.Server(self.work, self.work.parent/"练习", "mining-cad")
        first = server.call("sync_air_preview", dict(self.pair, offset=0, limit=2))["structuredContent"]
        self.assertEqual((first["next_offset"], len(first["terminals"])), (2,2))
        r = server.call("sync_air_preview", dict(self.pair, file=self.file, offset=16, limit=2))["structuredContent"]
        self.assertEqual([x["airway_id"] for x in r["segments"]], [17])
        self.assertEqual(r["preview_sha256"], self.plan["preview_sha256"])
        self.assertTrue(server.call("sync_air_preview",dict(self.pair, offset=17, file=self.file))["isError"])
        with self.assertRaises(ValueError):
            api.Desk(self.work).request("air_folder", {"file":self.file})
        with self.assertRaises(ValueError):
            api.Desk(self.work).request("air_choose", {})
        with self.assertRaises(ValueError):
            api.Desk(self.work).request("air_fork", dict(self.args, extra=1))


if __name__ == "__main__":
    unittest.main()
