"""Offline contract checks for the portable text skill. Uses only bundled synthetic samples."""
from collections import Counter
from io import BytesIO
from pathlib import Path
import json
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import build_skill as b


def examples(text):
    return [json.loads(v) for v in re.findall(r"```json\n(.+?)\n```",text,re.DOTALL)]


class SkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=b.contents()
        cls.index=b.load(b.AI/"index.json")["sheets"]

    def text(self,name):
        return self.data["references/"+name+".md"].decode()

    def test_archive_roundtrip_and_scope(self):
        raw=b.archive(self.data)
        self.assertEqual(raw,b.archive(b.contents()))
        with ZipFile(BytesIO(raw)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()),14)
            self.assertEqual({str(Path(v).suffix) for v in z.namelist()},{".md",".yaml"})
            for k in z.namelist():
                self.assertTrue(k.startswith(b.NAME+"/"))
                self.assertNotIn("..",k)
                self.assertEqual(z.read(k),self.data[k.split("/",1)[1]])

    def test_sample_presets_assessed_from_rendered_cards(self):
        cases=Counter()
        for code,route in self.index.items():
            preset,=examples(self.text(code))
            page=b.load(b.AI/route["check"])
            result=b.assess(page,preset)
            self.assertTrue(result["changes"])
            self.assertEqual(result["scope"],preset["scope"])
            cases[result["scope"]]+=1
            if code=="UG-03":
                self.assertNotIn("legend",route["schemas"])
                self.assertEqual(set(preset["data"]),{"SECTION_POINT"})
            if code=="REPORT":
                self.assertTrue(preset["data"].keys()<=set(page["editable"]["frame"]["fields"]))
        self.assertEqual(cases,{"layers":6,"frame":3,"legend":1})

    def test_actual_bindings_match_all_possible_effects(self):
        totals=Counter()
        for code,route in self.index.items():
            page=b.load(b.AI/route["check"])
            editable=page["editable"]
            for key,it in editable["legend"]["items"].items():
                totals["items"]+=1
                if "sync" not in it["fields"]:
                    continue
                vals=dict(color="#3a2178",width=80,dash="dot",symbol="diamond",fill="#edf4bc",point=120)
                fields={k:v for k,v in vals.items() if k in it["fields"]}
                data={"items":{key:dict(fields,sync=True)}}
                preset=dict(schema="mining-cad-preset/1",scope="legend",name="核对图例",data=data)
                effects=b.assess(page,preset)["legend_effects"]
                actual={(v["layer"],v["field"]) for v in effects if v["legend"]==key}
                table=set()
                for row in self.text(code).splitlines():
                    if not row.startswith("| `"+key+"` | `"):
                        continue
                    tag,layer,raw=[v.strip().strip("`") for v in row.split("|")[1:-1]]
                    self.assertEqual(tag,key)
                    table.update((layer,f) for f in raw.split())
                self.assertEqual(actual,table,(code,key))
                totals.update(linked=1,fields=len(fields),effects=len(actual))
                totals.update(v["scope"] for v in effects)
        self.assertEqual(totals,dict(items=47,linked=43,fields=133,effects=163,partial=16,all=147))

    def test_sources_and_scope(self):
        seen=set()
        sources=set()
        for code,route in self.index.items():
            text=self.text(code)
            data=b.load(b.AI/route["rules"])
            for row in data["rules"]:
                src=row["source"]
                known=data["sources"][src]
                candidates=[known["url"]]+[d["url"] for d in known.get("references",[])]
                match=[s for s in text.splitlines() if s.startswith("| "+row["title"]+" | ")]
                self.assertEqual(len(match),1)
                self.assertIn(row["clause"],match[0])
                self.assertIn(row["evidence"],match[0])
                self.assertTrue(any("("+link+")" in match[0] for link in candidates))
                self.assertIn(row["text"],match[0])
                seen.add(row["id"])
                sources.add(src)
            for url in re.findall(r"\]\(([^)]+)\)",text):
                if url.startswith(b.BASE):
                    p=(b.AI/url[len(b.BASE):]).resolve(strict=True)
                    self.assertTrue(p.is_relative_to(b.AI))
                    self.assertIsInstance(b.load(p),dict)
        self.assertEqual(len(seen),44)
        source_index=b.load(b.ROOT/"skills/mining-cad/scripts/cad_standards.json")["sources"]
        other="GB/T 50593-2010"
        self.assertEqual(len(source_index),19)
        self.assertEqual(set(source_index)-sources,{other})
        self.assertIn(source_index[other]["url"],self.text("register"))
        for code in self.index:
            self.assertNotIn(other,self.text(code))

    def test_register_items(self):
        basis=b.load(b.HERE/"register/basis.json")
        text=self.text("register")
        self.assertEqual([len(basis["groups"][k]) for k in ("open","underground","marking","vent")],[9,10,6,5])
        for group in basis["groups"].values():
            for line in group:
                self.assertIn("| "+line["id"]+" | "+line["name"],text)
                for child in line.get("parts",[]):
                    self.assertIn(child["id"]+" "+child["name"],text)
        for row in basis["sources"].values():
            self.assertIn("("+row["url"]+")",text)

    def test_review_vectors(self):
        preset,impact=examples(self.text("review"))
        self.assertEqual(preset,b.load(b.HERE/"proof/wind-widths.json"))
        self.assertEqual(impact,b.load(b.AI/"impact/result.json"))
        changes=b.assess(b.load(b.AI/"checks/UG-04.json"),preset)["changes"]
        self.assertEqual({v["path"] for v in changes},{"items."+k+"."+f for f in ("width","sync")
                                                      for k in ("VENT_FORWARD","VENT_REVERSE")})

    def test_changes_and_extra_files_refused(self):
        with TemporaryDirectory() as tmp:
            fake=Path(tmp)
            for name,data in self.data.items():
                path=fake/name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(data)
            with patch.object(b,"KIT",fake),patch.object(b,"cards",return_value={
                    k.split("/",1)[1]:v for k,v in self.data.items() if k.startswith("references/")}):
                self.assertEqual(b.contents(),self.data)
                p=fake/"references/RD-03.md"
                p.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    b.contents()
                p.write_bytes(self.data["references/RD-03.md"])
                (fake/"non-public.txt").write_bytes(b"do not distribute")
                with self.assertRaises(ValueError):
                    b.contents()


if __name__=="__main__":
    unittest.main()
