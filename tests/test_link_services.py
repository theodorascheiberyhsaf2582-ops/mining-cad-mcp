"""File-based tests for the three services. Never launch commercial software."""
from pathlib import Path
from types import SimpleNamespace
import gzip, json, os, sys, tempfile, unittest
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'src/skills').is_dir():ROOT=ROOT/'src'
sys.path.insert(0,str(ROOT/'skills/3dmine-control/scripts'))
import mcp_setup, mine_mcp, mine_link as link, link_mcp
vent=link.mod("vent_bridge")
cad=link.mod("mine_cad")


class LinkServices(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.work=Path(td.name)/'项目'
        self.work.mkdir()
        self.servers={key:mine_mcp.Server(self.work,self.work.parent/'练习',key) for key in mcp_setup.CATALOG}
        self.spec=json.loads((vent.SCRIPT.parent/'assets/loop.json').read_bytes())
    def call(self,name,**args):
        target="ventsim" if name.startswith("vent_") else "hintcad" if name.startswith("hint_") else "mine3d"
        reply=self.servers[target].call(name,args)
        self.assertFalse(reply['isError'],str(reply)[:500])
        return reply['structuredContent']
    def test_isolated_catalogs(self):
        keys=set()
        for key,svc in self.servers.items():
            self.assertEqual(set(svc.catalog),mcp_setup.CATALOG[key])
            self.assertEqual(set(svc.handlers),set(svc.catalog))
            self.assertFalse(set(svc.catalog)&keys)
            keys.update(svc.catalog)
        self.assertEqual(len(keys),99)
        cad_tools={"cad_standards","cad_style_assess","cad_style_preview","cad_style_save_as"}
        self.assertTrue(cad_tools <= self.servers["mine3d"].catalog.keys())
        for key in ("hintcad","ventsim"):
            self.assertTrue(cad_tools.isdisjoint(self.servers[key].catalog))
        self.assertTrue(self.servers['ventsim'].call('hint_status',{})['isError'])
        self.assertTrue(self.servers['hintcad'].call('hint_status',{'extra':1})['isError'])
    def test_reserved_names_and_seals(self):
        for name in ('..','联合建模','3DMine运行','3DMine原生','原生联动','A/B','A:stream',' bad','folder.'):
            with self.subTest(name=name),self.assertRaises(ValueError):link.single(name)
        for seal in link.project_inputs.SEALS:
            parent=self.work/seal.replace('.json','');parent.mkdir()
            (parent/seal).write_bytes(b'{}')
            with self.subTest(seal=seal),self.assertRaises(ValueError):link.folder(parent/'nested')
    def test_bad_combinations(self):
        for options in (dict(targets=['gis','gis']),dict(targets=['cad'],all_segments=True),
                        dict(targets=['solidcraft'],all_segments=True,segment=2),dict(targets=['hintcad'],scene='design'),
                        dict(targets=['gis'],dwg=True),dict(targets=['hintcad'],start_station_m=1.00002)):
            with self.subTest(opts=options),self.assertRaises(ValueError):link.build(self.work,'demo','batch',**options)
        self.assertFalse((self.work/link.FOLDER).exists())
    def test_balance_must_be_explicit(self):
        with mock.patch.object(link,'_source',return_value=(self.work,dict(baseline_sha256='a'*64,teaching=True,status='study'))):
            for body in (b'{}',b'{"balance":"unbalanced"}'):
                (self.work/'状态.json').write_bytes(body)
                with self.assertRaisesRegex(link.LinkError,'收支'):link.status(self.work,'demo')
    def test_dxf_fallback_and_layers(self):
        item=SimpleNamespace(layer='W',vertices=((4,5,6),(4.5,5.5,6)))
        m=SimpleNamespace(layers=['W'],strings=[item],meshes=[])
        with mock.patch.dict(os.environ,{'AUTOCAD2026_HOME':str(self.work/'missing')}),mock.patch.object(cad,'_run') as run:
            info=cad.build(m,self.work/'draft',dwg=True)
            run.assert_not_called()
            self.assertEqual(info['status'],'dwg_unverified')
            self.assertEqual([x.name for x in (self.work/'draft').iterdir()],['mine.dxf'])
        for layer in ('W\n0\nENDSEC','A\0B','x'*32):
            m.layers=[layer];item.layer=layer
            with self.assertRaises(ValueError):cad.encode(m)
    def test_demo_no_vendor_and_tamper(self):
        with mock.patch.dict(os.environ,{'VENTSIM_DESIGN_HOME':str(self.work/'missing')}):
            self.assertFalse(self.call('vent_status')['can_create_vsm'])
            example=self.call('vent_demo',batch='教学')
            item=example['results']['ventsim']
            self.assertEqual(item['status'],'independent_only')
            self.assertFalse(item['native_solver_verified'])
            self.assertEqual(item['metrics']['airways'],7)
            self.assertFalse((Path(example['folder'])/'ventsim/independent.vsm').exists())
            self.assertTrue(self.call('vent_verify',batch='教学',expected_sha256=example['sha256'])['ok'])
            self.assertFalse(self.call('link_verify',batch='教学',expected_sha256='0'*64)['ok'])
            self.assertTrue(self.servers['ventsim'].call('vent_demo',{'batch':'教学'})['isError'])
            rogue=Path(example['folder'])/'extra.txt';rogue.write_bytes(b'X')
            self.assertFalse(self.call('link_verify',batch='教学')['ok'])
            rogue.unlink()
            (Path(example['folder'])/'ventsim/flows.csv').write_bytes(b'edit')
            self.assertFalse(self.call('vent_verify',batch='教学')['ok'])
    def test_vent_original_settings(self):
        if not vent.status()['template_match']:self.skipTest('no locally verified example')
        result=vent.create(self.spec,self.work/'generated')
        self.assertTrue(result['initial_verified'])
        path=self.work/'generated/initial.vsm'
        body=path.read_bytes()
        rows=(gzip.decompress(body) if body.startswith(b'\x1f\x8b') else body).decode('utf-8-sig').splitlines()
        idx=next(i for i,k in enumerate(rows) if k.startswith('MAIN\t'))
        labels=rows[idx].split('\t')
        for col in ('Branch Flags','Shape Type','Pressure Fix','QuantityFix','kFactor','X2'):
            changed=rows[:]
            row=changed[idx+1].split('\t')
            row[labels.index(col)]='9999'
            changed[idx+1]='\t'.join(row)
            back=self.work/'altered.vsm'
            back.write_bytes(('\n'.join(changed)+'\n').encode('utf8'))
            with self.subTest(column=col),self.assertRaises(ValueError):vent.check_geometry(self.spec,back)
        scenario=self.work/'test.csv'
        scenario.write_bytes(b'Script,Unique No,Width\n1,1,4\n')
        with self.assertRaisesRegex(vent.VError,'没有静态脚本设置'):
            vent.static_run(path,scenario,self.work/'unused',link.sha(path),link.sha(scenario))
        self.assertFalse((self.work/'unused').exists())
    def test_hint_compare_distinguishes_changes(self):
        def payload(out):
            (out/'hintcad').mkdir()
            (out/'hintcad/road.dmx').write_bytes(b'HINTCAD5.83_DMX_SHUJU\n0 120\n15 122\n')
            return {'results':{'hintcad':{'status':'file_verified'}}}
        batch=link._publish(self.work,'道路',payload)
        f=self.work/'return.dmx'
        compare=lambda:self.call('hint_compare',batch='道路',returned=f.name,expected_sha256=batch['sha256'])
        with mock.patch.object(link.mod('hint_road'),'verify',return_value={'ok':True}):
            f.write_bytes(b'HINTCAD5.83_DMX_SHUJU\n0 120\n15 122\n')
            read=compare()
            self.assertTrue(read['ok'] and read['same_bytes'] and not read['native_verified'])
            f.write_bytes(b'HINTCAD5.83_DMX_SHUJU\n0 120\n15 121\n')
            self.assertEqual(compare()['first_different_record'],2)
            f.write_bytes(b'HINTCAD5.83_DMX_SHUJU\n0 120\n15 122\n30 123\n')
            self.assertEqual(compare()['first_different_record'],3)


if __name__=='__main__':unittest.main()
