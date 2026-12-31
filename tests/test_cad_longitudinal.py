"""Synthetic road profile regression tests. No project or CAD process required."""
import base64
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'src/skills').is_dir():ROOT/='src'
for mod in ('3dmine-control','ventsim-control','solidcraft-control','hintcad-control','mining-cad'):
    sys.path.insert(0,str(ROOT/'skills'/mod/'scripts'))

import cad_plot as plot
from cad_longitudinal import longitudinal_sheet


def model(samples):
    points=[];rows=[]
    for s,z,g in samples:
        center=len(points)//3
        points.extend([s,0,z-100,s,-4,z-100.5,s,4,z-100.5])
        rows.append([s,center,1,1,0,1,[[0,g],[-8,g+1]] if g is not None else [],
                     [[0,g],[8,g+2]] if g is not None else [],17,-31])
    return dict(schema='mining-road-view/1',origin=[900,1000,100],sections=rows,points=points,
                check=dict(ground_checked=True,station_count=len(rows)),gaps=[])


def page(data,index=0,verified=True):
    return longitudinal_sheet(data,dict(ground=verified,stations=len(data['sections'])),
                              '模拟路线','c'*64,index)


def layer(sheet,name):
    return [op for op in sheet['ops'] if op['layer']==name]


SAMPLES=[(-3.125,105,108),(-1,103,102.25),(1,102,None),(4,101,101),(97,100,100.00001)]


class ProfileTest(unittest.TestCase):
    def setUp(self):
        # Exercise geometry and DXF even in a source checkout without the optional font pack.
        if find_spec('reportlab'):
            try:
                plot._fonts()
                return
            except ValueError:
                pass
        self.enterContext(patch.object(plot,'text_width',lambda s,size,bold=False:len(s)*size*.75))

    def test_current_values_real_spacing_and_no_input_writes(self):
        data=model(SAMPLES);saved=deepcopy(data)
        drawing=page(data,1)
        self.assertEqual(data,saved)
        self.assertEqual(drawing['code'],'RD-03')
        self.assertEqual(drawing['unit'],'桩号、高程 / m')
        self.assertEqual(drawing['ratio'],'横纵见图内')
        self.assertNotIn('world',drawing)
        self.assertIn('-K0+001.000',drawing['detail'])
        self.assertEqual(drawing['station'],-1)
        q=drawing['longitudinal']
        self.assertEqual(set(q),set('index station design ground difference start end stations ground_count horizontal vertical'.split()))
        self.assertEqual(json.loads(json.dumps(q,allow_nan=False)),q)
        self.assertEqual([q[k] for k in ('index','station','design','ground','difference')],[1,-1,103,102.25,-.75])
        self.assertEqual((q['start'],q['end'],q['stations'],q['ground_count']),(-3.125,97,5,4))
        design,=layer(drawing,'PROFILE_TRACE')
        pts=design['xy']
        self.assertEqual(len(pts),len(SAMPLES))
        for (x,y),(s,z,_) in zip(pts,SAMPLES):
            self.assertAlmostEqual((x-pts[0][0])*q['horizontal']/1000,s-SAMPLES[0][0])
            self.assertAlmostEqual((pts[0][1]-y)*q['vertical']/1000,z-SAMPLES[0][1])
        cursor=next(op for op in layer(drawing,'PROFILE_SELECTED') if op['type']=='path')
        self.assertEqual(cursor['xy'][0][0],pts[1][0])

    def test_gap_splits_polylines_and_never_borrows_endpoint_values(self):
        drawing=page(model(SAMPLES),2)
        q=drawing['longitudinal']
        self.assertIsNone(q['ground']);self.assertIsNone(q['difference'])
        lines=layer(drawing,'PROFILE_GROUND')
        self.assertEqual([len(op['xy']) for op in lines],[2,2])
        pts=layer(drawing,'PROFILE_TRACE')[0]['xy']
        self.assertEqual([p[0] for op in lines for p in op['xy']],[pts[i][0] for i in (0,1,3,4)])
        self.assertEqual([op['value'] for op in layer(drawing,'PROFILE_VALUE')][-2:],['缺测','缺测'])
        self.assertTrue(lines and all(not op['dash'] and op['width']==.18 for op in lines))

    def test_unverified_ground_and_inconsistent_centre_are_unknown(self):
        for variant in ('card','view','wrong-side','elevation','nan','single-side'):
            data=model(SAMPLES)
            if variant=='view':data['check']['ground_checked']=False
            row=data['sections'][0]
            if variant=='wrong-side':row[6][0][0]=-2
            if variant=='elevation':row[7][0][1]+=1
            if variant=='nan':row[7][0][1]=float('nan')
            if variant=='single-side':row[6]=None
            drawing=page(data,verified=variant!='card')
            self.assertIsNone(drawing['longitudinal']['ground'])
            if variant in ('card','view'):
                self.assertEqual(layer(drawing,'PROFILE_GROUND'),[])
            else:
                self.assertEqual(layer(drawing,'PROFILE_GROUND')[0]['type'],'circle')

    def test_flat_mixed_scales_and_zero_are_not_missing(self):
        for samples in ([(0,0,0),(300,0,0)],[(0,0,0),(1,30,None)]):
            drawing=page(model(samples))
            q=drawing['longitudinal']
            self.assertEqual(q['difference'],0)
            self.assertEqual(layer(drawing,'PROFILE_VALUE')[-1]['value'],'0.000')
            self.assertGreater(q['horizontal'],0);self.assertGreater(q['vertical'],0)
            self.assertNotEqual(q['horizontal'],q['vertical'])
            self.assertIn('图示斜率不表示真实坡角。',[op['value'] for op in layer(drawing,'NOTES')])
            self.assertTrue(list(plot.primitives(drawing,False)))

    def test_invalid_profile_does_not_prevent_other_sheets(self):
        for samples in ([],[(1,2,None)],[(1,2,None),(1,3,None)],[(3,2,None),(1,3,None)]):
            self.assertIsNone(page(model(samples)))
        for index in (-1,True,5):
            self.assertIsNone(page(model(SAMPLES),index))
        for bad in (float('inf'),float('nan'),None,True):
            data=model(SAMPLES);data['points'][2]=bad
            self.assertIsNone(page(data))
        data=model(SAMPLES);data['sections'][0][1]=-1
        self.assertIsNone(page(data))

    def test_display_and_dxf_readback(self):
        drawing=page(model(SAMPLES))
        for mono in (False,True):
            raw=plot.dxf(drawing,mono)
            audit=plot.compare(raw)
            self.assertEqual(audit['units'],'mm')
            self.assertEqual(audit['view_height'],297)
            entities,_,unit,_=plot._records(raw)
            self.assertEqual(unit,4)
            def texts(name):
                return [tags[3] for tags,pos in entities.values() if tags[:2]==(name,'TEXT')]
            self.assertEqual(texts('PROFILE_VALUE'),['-K0+003.125','1','105.000','108.000','+3.000'])
            self.assertEqual(texts('PROFILE_SELECTED'),['-K0+003.125'])
            self.assertEqual(len(texts('PROFILE_SCALE')),2)
            self.assertEqual(len(texts('STATION_TABLE')),30)
            self.assertIsNone(plot.preview_vectors(drawing,mono)['measure'])
            if mono:
                for tags,pos in entities.values():
                    rgb=tags[2][2]
                    self.assertEqual(len({rgb>>16,(rgb>>8)&255,rgb&255}),1)

    @unittest.skipUnless(find_spec('reportlab') and find_spec('PIL'),'Requires PDF and preview libraries')
    def test_real_pdf_and_thumbnail(self):
        try:plot._fonts()
        except ValueError:self.skipTest('Requires the portable font pack')
        drawing=page(model(SAMPLES),3)
        for mono in (False,True):
            self.assertTrue(plot.pdf([drawing],mono).startswith(b'%PDF-'))
            self.assertTrue(base64.b64decode(plot.thumbnail(drawing,mono)).startswith(b'\x89PNG'))


if __name__=='__main__':
    unittest.main()
