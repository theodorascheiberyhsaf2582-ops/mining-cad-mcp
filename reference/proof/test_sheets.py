"""Regression tests use synthetic pages only. No drawing files are opened in CAD."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheets as p
import brief
from pypdf import PdfReader


def lines(page):
    result = []
    width, rgb, dash, geom = None, (), (), []
    matrix = None
    for operands, key in page.get_contents().operations:
        if key == b"cm":
            matrix = tuple(map(float, operands))
        elif key == b"w":
            width = float(operands[0])
        elif key == b"RG":
            rgb = "#"+"".join(f"{round(float(c)*255):02x}" for c in operands)
        elif key == b"d":
            dash = list(map(float, operands[0]))
        elif key == b"m":
            geom = [tuple(map(float, operands))]
        elif key == b"l":
            geom.append(tuple(map(float, operands)))
        elif key == b"S" and len(geom) == 2:
            if not matrix or matrix[1:] != (0, 0, matrix[0], 0, 0):
                raise AssertionError("出现额外的纸面变换")
            k = matrix[0]*25.4/72
            result.append((tuple((x*k, 297-y*k) for x,y in geom),width*k,rgb,dash))
    return result


def entry(k):
    return p.read(p.AI / "checks" / (k+".json"))


def find(records, x, y, a=None, b=None):
    expected = (x,y,a,b)
    matches = [row for row in records if all(t is None or abs(t-v)<.0002 for t,v in zip(expected,(*row[0][0],*row[0][1])))]
    if len(matches) != 1:
        raise AssertionError(f"定位线条失败 {expected} 匹配 {len(matches)}")
    return matches[0]


class PenProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = p.create_files()
        cls.info = json.loads(cls.files["proof.json"])
        cls.pdf = PdfReader(BytesIO(cls.files["proof.pdf"]))
        cls.sections = cls.info["sections"]
        cls.pens = [row for s in cls.sections for row in s["samples"]]

    def test_pdf_and_dxf_agree_on_units_and_layout(self):
        self.assertEqual(len(self.pdf.pages),12)
        self.assertEqual(len(self.pdf.outline),12)
        for page, detail in zip(self.pdf.pages, self.info["pages"], strict=True):
            self.assertAlmostEqual(float(page.mediabox.width)*25.4/72,420,places=3)
            self.assertAlmostEqual(float(page.mediabox.height)*25.4/72,297,places=3)
            dxf = self.files[detail["dxf"]]
            parsed = p.plot.compare(dxf)
            self.assertEqual(parsed["units"],"mm")
            self.assertEqual(parsed["entities"],detail["entities"])
            self.assertEqual(parsed["view_height"],297)
            self.assertIn(detail["code"],page.extract_text())

    def test_both_rulers_and_clearances_are_physical(self):
        rows = lines(self.pdf.pages[0])
        x = find(rows,52,74,152,74)[0]
        y = find(rows,52,74,52,174)[0]
        for pair in (x,y):
            self.assertAlmostEqual(p.math.dist(*pair),100,places=4)
        for i in range(101):
            h = 5 if i%10==0 else 3 if i%5==0 else 1.4
            find(rows,52+i,74,52+i,74+h)
            find(rows,52,74+i,52+h,74+i)
        for i,gap in enumerate([.50,.70,1.00]):
            n = 219+13*i
            left = find(rows,59,n-(gap+.35)/2,117)
            right = find(rows,59,n+(gap+.35)/2,117)
            physical = abs(left[0][0][1]-right[0][0][1])-(left[1]+right[1])/2
            self.assertAlmostEqual(physical,gap,places=5)
        for i,value in enumerate([.13,.18,.25,.35,.50,.70,1,1.40,2]):
            for x in [211,272]:
                stroke = find(rows,x,74+11.8*i,x+50)
                self.assertAlmostEqual(stroke[1],value,places=5)

    def test_fixed_examples_are_independent_of_project(self):
        data = self.info["controls"]
        a,b,c = data["doors"]
        self.assertEqual(a["drawing"],b["drawing"])
        self.assertEqual(b["legend"],c["legend"])
        self.assertEqual(c["legend"],c["drawing"])
        self.assertNotEqual(a["legend"],c["legend"])
        self.assertEqual(a["drawing"]["gray"],c["drawing"]["gray"])
        self.assertEqual(a["drawing"]["width_mm"],.48)
        self.assertEqual(a["drawing"]["cad_mm"],.50)
        self.assertEqual(c["drawing"]["cad_mm"],.70)
        self.assertEqual([v["symbol"] for v in data["points"]],list(p.SHAPES))
        self.assertEqual([len(v["strokes"]) for v in data["frames"]],[1,2,2])
        block = lines(self.pdf.pages[1])
        for i,obj in enumerate((a,b,c)):
            for x,end,k in ((111,154,"legend"),(174,232,"drawing"),(250,301,"drawing")):
                _,w,col,_ = find(block,x,81+i*27,end)
                self.assertAlmostEqual(w,obj[k]["width_mm"],places=5)
                self.assertEqual(col,obj[k]["gray" if x==250 else "color"])

    def test_swatch_geometry_and_cad_layers(self):
        self.assertEqual(len(self.pens),111)
        self.assertEqual(sum(s["inspected"] for s in self.sections),199)
        self.assertEqual(sum(s["width_mm"]!=s["cad_mm"] for s in self.pens),48)
        for i,section in enumerate(self.sections,3):
            rows = lines(self.pdf.pages[i-1])
            patterns = {}
            entities,layers,unit,_ = p.plot._records(self.files[f"P-{i:02d}.dxf"],used_patterns=patterns)
            self.assertEqual(unit,4)
            step = min(16.,175.2/len(section["samples"]))
            for n,sample in enumerate(section["samples"]):
                for prefix,colour,x,end in (("C_","color",162,204),("M_","gray",216,257)):
                    layer = prefix+sample["key"]
                    self.assertIn(layer,layers)
                    style = [s[2] for s,_ in entities.values() if s[0]==layer]
                    self.assertEqual(len(style),1)
                    width,pattern,col = style[0]
                    self.assertEqual(width,round(sample["cad_mm"]*100))
                    self.assertEqual(col,int(sample[colour][1:],16))
                    if "dash_mm" in sample:
                        expected = tuple(v*(-1)**j for j,v in enumerate(p.plot.dxf_pattern(sample["dash_mm"])))
                        self.assertEqual(patterns[pattern],expected)
                        _,w,rgb,dash = find(rows,x,66+(n+.5)*step,end)
                        self.assertAlmostEqual(w,sample["width_mm"],places=5)
                        self.assertEqual(rgb,sample[colour])
                        self.assertEqual(dash,sample["dash_mm"])

    def test_gray_matches_are_within_each_sheet(self):
        groups = [g for s in self.sections for g in s["same_gray_cad"]]
        self.assertEqual(len(groups),12)
        self.assertEqual(sum(len(g["keys"]) for g in groups),33)
        self.assertIn(["VENT_FORWARD","VENT_REVERSE"],[g["keys"] for g in groups])
        for sec in self.sections:
            for g in sec["same_gray_cad"]:
                items = [i for i in sec["samples"] if i.get("same_gray_cad")==g["tag"]]
                self.assertEqual({i["key"] for i in items},set(g["keys"]))
                self.assertEqual(len({(i["gray"],i["cad_mm"]) for i in items}),1)
                self.assertGreater(len({(i["color"],i["width_mm"],i.get("fill")) for i in items}),1)

    def test_print_data_omits_user_text_and_extra_keys(self):
        doc = entry("UG-04")
        reference = p.extract(doc)
        token = "PRIVATE_DRAWING_REF"
        doc["label"] = token
        doc["facts"] = [{"value":token}]
        rows = doc["editable"]["layers"]
        rows["VENT_DOOR"]["label"] = token
        rows[token] = deepcopy(rows["VENT_DOOR"])
        result = p.extract(doc)
        self.assertEqual(result["samples"],reference["samples"])
        self.assertEqual(result["skipped"]["unknown_key"],1)
        self.assertNotIn(token,p.json_file(result).decode("utf8"))
        output = p.create_files(doc)
        self.assertEqual(len(output),5)
        for data in output.values():
            self.assertNotIn(token.encode(),data)
        self.assertNotIn(token,"".join(pg.extract_text() for pg in PdfReader(BytesIO(output["proof.pdf"])).pages))

    def test_mixed_pen_is_not_guessed(self):
        for k in p.SEQUENCE:
            doc = entry(k)
            result = p.extract(doc)
            self.assertEqual(len(result["samples"])+sum(result["skipped"].values()),len(doc["editable"]["layers"]))
        doc = entry("UG-04")
        keys = {row["key"] for row in p.extract(doc)["samples"]}
        self.assertIn("VENT_DOOR",keys)
        self.assertNotIn("VENT_NODE",keys)
        self.assertNotIn("VENT_ANCHOR",keys)
        point = entry("UG-03")["editable"]["layers"]["SECTION_POINT"]
        point["paper"]["radius_mm"] = 5
        self.assertEqual(p.single(point),(None,"large_point"))

    def test_reject_invalid_inputs(self):
        for field,value in [
            ("mono",True),("sheet","bad"),("sheet","../unknown"),
            ("schema","mining-cad-preset/1"),("version","other")
        ]:
            doc = entry("UG-04")
            doc[field] = value
            with self.assertRaises(ValueError):
                p.extract(doc)
        for field,value in [
            ("color","bad"),("color","red"),("dash_mm",[True]),("dash_mm",[0,1]),
            ("width_mm",float("nan")),("width_mm",0),("width_mm",7),("width_mm",True)
        ]:
            doc = entry("UG-04")
            doc["editable"]["layers"]["VENT_DOOR"]["paper"][field] = value
            with self.assertRaises(ValueError):
                p.extract(doc)

    def test_no_overwrite_on_parse_error_or_existing_target(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root / "private.json").write_text('{"schema":"wrong","schema":"duplicate"}',encoding="utf8")
            with self.assertRaises(ValueError):
                p.main([str(root/"sub"),"--check",str(root/"private.json")])
            self.assertFalse((root/"sub").exists())
            with self.assertRaises(ValueError):
                p.main([str(root)])
            self.assertEqual({q.name for q in root.iterdir()},{"private.json"})

    def test_rebuild_deterministically(self):
        self.assertEqual(p.create_files(),self.files)
        for name, checksum in self.info["sha256"].items():
            self.assertEqual(p.sha256(self.files[name]).hexdigest(),checksum)



class WindTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import wind
        cls.files, cls.pages = wind.build()
        cls.meta = json.loads(cls.files["wind.json"])
        cls.pdf = PdfReader(BytesIO(cls.files["wind.pdf"]))

    def test_examples_never_change_flow_values_or_geometry(self):
        self.assertEqual(len(self.meta["changes"]),8)
        self.assertEqual(len(self.pages),5)
        self.assertEqual(len(self.pdf.pages),5)
        self.assertEqual(sum(i["area"]=="drawing" for i in self.meta["changes"]),5)
        for j in [1,3]:
            before, after = self.pages[j:j+2]
            self.assertEqual(before["vent"],after["vent"])
            self.assertEqual(before["world"],after["world"])
            for n,(a,b) in enumerate(zip(before["ops"][:-1],after["ops"][:-1],strict=True)):
                if a == b:
                    continue
                self.assertIn(n,{q["index"] for q in self.meta["changes"]})
                self.assertEqual(a,dict(b,width=a["width"]))
        for q,pg in enumerate(self.pdf.pages):
            self.assertIn("教学",pg.extract_text())
            self.assertIn("虚构",pg.extract_text())
            self.assertEqual(self.meta["pages"][q]["units"],"mm" if q==0 else "m")

    def test_cad_stroke_changes_are_limited_to_legend_and_direction(self):
        for a,b in [("02","03"),("04","05")]:
            def load(number):
                return p.plot._records(self.files["W-"+number+".dxf"])[0]
            old, new = load(a),load(b)
            self.assertEqual(old.keys(),new.keys())
            differences = []
            for key,(tags,coords) in old.items():
                after, pos = new[key]
                self.assertEqual(coords,pos)
                if tags == after:
                    continue
                self.assertEqual(tags[:2],after[:2])
                self.assertIn(tags[0],["PROOF_NOTE","VENT_FORWARD","VENT_REVERSE","LEGEND"])
                if tags[0]=="PROOF_NOTE":
                    continue
                differences.append(tags[0])
                self.assertEqual(tags[2][1:],after[2][1:])
                self.assertEqual(tags[2][0],70)
                self.assertIn(after[2][0],(60,80))
            self.assertEqual(len(differences),8)
            self.assertEqual(differences.count("LEGEND"),3)

    def test_gray_width_example_resolves_one_pair_only(self):
        old, new = self.meta["samples"]
        a,b = [{tuple(g["keys"]) for g in item["same_gray_cad"]} for item in [old,new]]
        self.assertEqual(a-b,{("VENT_FORWARD","VENT_REVERSE")})
        self.assertFalse(b-a)
        self.assertEqual(json.loads(self.files["wind-widths.json"]),p.read(p.HERE/"wind-widths.json"))


class PenBrief(unittest.TestCase):
    def setUp(self):
        self.doc = p.read(p.AI/"checks/UG-04.json")
        self.keys = ["VENT_REVERSE","VENT_FORWARD"]

    def test_handoff_is_reproducible_and_filtered(self):
        result = brief.select(self.doc,True,self.keys)
        self.assertEqual(result["count"],2)
        self.assertEqual(p.json_file(result),(p.HERE/"example-brief.json").read_bytes())
        self.assertEqual([s["cad_mm"] for s in result["samples"]],[.7,.7])
        self.assertEqual([s["width_mm"] for s in result["samples"]],[.72,.67])
        self.assertEqual([s["same_gray_cad"] for s in result["samples"]],["B","B"])
        for pen in result["samples"]:
            binding, = pen["legend_bindings"]
            self.assertIsNone(binding["sync"])
            self.assertTrue(binding["sync_supported"])
            self.assertEqual(binding["key"],pen["key"])
        with self.assertRaises(ValueError):
            brief.select(self.doc,False,["not_catalogued"])

    def test_filter_applies_to_all_examples(self):
        count = shown = 0
        for key in p.SEQUENCE:
            doc = p.read(p.AI/"checks"/(key+".json"))
            a,b = brief.select(doc),brief.select(doc,True)
            count += a["count"]
            shown += b["count"]
            self.assertEqual(b["samples"],[s for s in a["samples"] if "same_gray_cad" in s or
                                             s["cad_mm"] != s["width_mm"]])
            self.assertTrue(all("width" in s["layers_fields"] for s in a["samples"]))
            self.assertLess(len(p.json_file(a)),65536)
            if key == "RD-03":
                self.assertEqual(b["count"],0)
                with self.assertRaises(ValueError):
                    brief.select(doc,True,[a["samples"][0]["key"]])
        self.assertEqual((count,shown),(111,71))

    def test_default_index_and_local_references(self):
        result = brief.index()
        self.assertEqual(p.json_file(result),(p.HERE/"index.json").read_bytes())
        self.assertTrue(result["synthetic"])
        rows = list(result["sheets"].values())
        self.assertEqual([o["p_page"] for o in rows],list(range(3,13)))
        self.assertEqual(sum(len(o["shifted"]) for o in rows),48)
        self.assertEqual(sum(len(o["same_gray_cad"]) for o in rows),12)
        for row in rows:
            for name in [row["rules"],row["check"],*row["schemas"].values()]:
                dest = (p.HERE/name).resolve(strict=True)
                self.assertTrue(dest.is_relative_to(p.AI))
                self.assertIsInstance(p.read(dest),dict)

    def test_free_text_is_not_echoed(self):
        baseline = brief.select(self.doc)
        private = "INTERNAL_NOTE_FOR_TEST"
        ed = self.doc["editable"]
        self.doc.update(project=private,items=[private],path=private,title=private)
        ed["layers"][private] = deepcopy(ed["layers"]["VENT_FORWARD"])
        for row in ed["layers"].values():
            row.update(label=private,path=private)
            row.setdefault("base",{})[private] = private
            row.setdefault("bindings",{})[private] = ["width",private]
        ed["legend"]["items"][private] = dict(fields=["width"])
        for row in ed["legend"]["items"].values():
            row.update(label=private,style={"label":private})
            row["fields"].append(private)
        self.assertEqual(brief.select(self.doc),baseline)

    @staticmethod
    def road_page(both=False):
        sys.path[:0] = [str(p.ROOT/"tests"), str(p.ROOT/"skills/3dmine-control/scripts")]
        from test_cad_assess import cad,road,review
        r = road()
        if both:
            r["gaps"].append([50,"right"])
        return cad.cross_sheet(r,"合成路线","a"*64,1,series=True),review

    def test_legend_settings_distinct_from_actual_coverage(self):
        for both in (False,True):
            page,review = self.road_page(both)
            for mode in [None,False,True]:
                style = dict(width=35)
                if mode is not None:
                    style["sync"] = mode
                d = review(page,layers=dict(ENDPOINT=dict(color="#172f40")),legend=dict(items=dict(GAP_LINE=style)))
                row, = brief.select(d,keys=["ENDPOINT"])["samples"]
                target, = row["legend_bindings"]
                self.assertIs(target["sync"],mode)
                self.assertEqual(target["explicit"],["width"])
                self.assertEqual(target["applies"],{"width":"all" if both else "partial"} if mode else {})
                self.assertEqual(row["width_mm"],.35)

    def test_precision_boundary_rechecks_actual_dxf(self):
        page,review = self.road_page()
        pen = next(o for o in page["ops"] if o["layer"]=="DESIGN_LINE")
        pen["width"] = .350001
        d = review(page)
        self.assertEqual(p.number_mm(.350001),"0.350001")
        self.assertEqual(p.number_mm(.35),"0.35")
        self.assertEqual(len(p.create_files(d)),5)
        pen["width"] = .3250001
        d = review(page)
        s = d["editable"]["layers"]["DESIGN_LINE"]
        self.assertEqual((s["paper"]["width_mm"],s["dxf"]["width_mm"]),(.325,.35))
        self.assertEqual(p.single(s),(None,"dxf_precision"))
        self.assertEqual(p.extract(d)["skipped"]["dxf_precision"],1)
        page["ops"].append(dict(pen,width=.3249999))
        d = review(page)
        row = d["editable"]["layers"]["DESIGN_LINE"]
        self.assertIsNone(row["dxf"]["width_mm"])
        self.assertEqual(p.single(row),(None,"dxf_mixed"))
        self.assertNotIn("DESIGN_LINE",[x["key"] for x in brief.select(d)["samples"]])

    def test_object_shape_cannot_exceed_catalogue(self):
        doc = entry("RD-02")
        item = doc["editable"]["legend"]["items"]["GAP_LINE"]
        row = doc["editable"]["layers"]["GAP_LINE"]
        row["base"]["symbol"] = "square"
        row["bindings"]["GAP_LINE"].append("symbol")
        item["fields"].append("symbol")
        sample, = brief.select(doc,keys=["GAP_LINE"])["samples"]
        self.assertNotIn("symbol",sample["layers_fields"])
        self.assertNotIn("symbol",sample["legend_bindings"][0]["fields"])

    def test_sync_state_keeps_explicit_false(self):
        target = self.doc["editable"]["legend"]["items"]["VENT_FORWARD"]
        for value in [False,True]:
            target["style"] = dict(sync=value,width=70)
            packet = brief.select(self.doc,keys=["VENT_FORWARD"])
            binding = packet["samples"][0]["legend_bindings"][0]
            self.assertIs(binding["sync"],value)
            self.assertEqual(binding["explicit"],["width"])
            self.assertEqual(binding["applies"],{})
        for bad in ["note",0,None,1]:
            target["style"] = dict(sync=bad)
            with self.assertRaises(ValueError):
                brief.select(self.doc)


if __name__ == "__main__":
    unittest.main()
