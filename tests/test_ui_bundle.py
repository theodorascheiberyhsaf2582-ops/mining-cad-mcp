"""Check the static module payload without connecting to any session or opening a browser."""
import base64
import gzip
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'src/skills').is_dir():
    ROOT/='src'
for mod in ('3dmine-control','ventsim-control','solidcraft-control','hintcad-control','mining-cad'):
    sys.path.insert(0,str(ROOT/'skills'/mod/'scripts'))
import desk_api as api


def source(name):
    value=(api.HERE/name).read_text('utf8')
    if name!='mine_scene/viewer.js':
        value=api._desktop_script(value)
    return value.replace('</script','<\\/script').replace('<!--','<\\!--')


class StaticModules(unittest.TestCase):
    def test_order_and_bytes_match_trusted_assets_in_both_hosts(self):
        template=(api.HERE/'desk.html').read_text('utf8')
        tail=template.split('{{WIND_LAB}}')[1].split('{{YUNXIU}}')[0]
        names=re.findall(r'<script>\{\{([\w.]+)\}\}</script>',tail)
        self.assertEqual(tuple(names),api._UI_SCRIPTS)
        expected=[source(n) for n in names]
        expected.append(source('yunxiu/viewer.js')+'\n'+source('yunxiu/embed.js'))
        expected.append(source('mine_scene/viewer.js'))
        for desktop,encoding in ((True,'utf-16le'),(False,'utf8')):
            with self.subTest(desktop=desktop):
                page=api.html(desktop=desktop)
                self.assertLess(len(page.encode(encoding)),2088960)
                self.assertEqual(page.count('/* workbench modules */'),1)
                self.assertEqual(page.count('id="cadPrint"'),1)
                self.assertNotIn('/*CAD_SHEETS*/',page)
                loader=page.split('/* workbench modules */')[1].split('/* end workbench modules */')[0]
                self.assertIn("script-src 'unsafe-inline'",page)
                self.assertNotIn("'unsafe-eval'",page)
                for forbidden in ['eval(','new Function(','fetch(','.src=','innerHTML=']:
                    self.assertFalse(forbidden in loader.replace(expected[names.index('desk_marks.js')],''),forbidden)
                encoded=re.search(r"atob\('([A-Za-z0-9+/=]+)'\)",loader)[1]
                modules=json.loads(gzip.decompress(base64.b64decode(encoded,validate=True)))
                i=names.index('desk_marks.js')
                self.assertIn('files.splice(%d,0,String.raw`%s`);'%(i,expected[i]),loader)
                modules.insert(i,expected[i])
                self.assertEqual(modules,expected)
                self.assertLess(page.index('/* end workbench modules */'),page.index("const sheet=$('desktopCSS');"))

    def test_no_loader_in_offline_exports(self):
        for desktop in (True,False):
            sample='</script><script>window.untrusted=true</script>'
            page=api.html(snapshot=dict(name=sample),desktop=desktop)
            self.assertNotIn(sample,page)
            self.assertNotIn('/* workbench modules */',page)
            self.assertNotIn('id="cadPrint"',page)
            self.assertNotIn('id="csPublish"',page)
            self.assertIn((api.HERE/'desk_live.js').read_text('utf8'),page)

    def test_incomplete_or_reordered_modules_abort_build(self):
        with self.assertRaises(ValueError):
            api._module_loader([])
        with patch.object(api,'_UI_SCRIPTS',api._UI_SCRIPTS[::-1]),self.assertRaises(ValueError):
            api.html()


if __name__=='__main__':
    unittest.main()
