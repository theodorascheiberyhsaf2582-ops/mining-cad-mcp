"""Independent closed forms and a discrete oracle for the intersection kernel."""
from itertools import product
from collections import Counter
import math
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if (ROOT/"src/skills").is_dir():
    ROOT = ROOT/"src"
for skill in ("3dmine-control", "mining-cad", "ventsim-control", "solidcraft-control", "hintcad-control"):
    sys.path.insert(0, str(ROOT/"skills"/skill/"scripts"))

import drift_union as U
import sync_model as M
import sync_quantities as Q


def box(i, xyz=(0.,0.,0.), size=(2.,2.,2.), transform=tuple):
    x,y,z=xyz
    a,b,c=size
    ring=[(x,y,z),(x+a,y,z),(x+a,y+b,z),(x,y+b,z)]
    return U.solid(i,[transform(p) for p in ring],[transform((u,v,w+c)) for u,v,w in ring])


class Coverage(unittest.TestCase):
    def test_nested_and_coincident_are_not_pairwise_subtractions(self):
        data={1:box(1),2:box(2),3:box(3),4:box(4,(.5,.5,.5),(1.,1.,1.))}
        z=U.measure(data,focus=[4,3,2,1],render=True)
        self.assertEqual(z["summary"]["union_m3"],8.)
        self.assertEqual(z["summary"]["gross_m3"],25.)
        self.assertEqual(z["summary"]["pair_sum_m3"],27.)
        self.assertEqual(z["summary"]["pair_excess_m3"],10.)
        self.assertEqual(z["summary"]["deduction_m3"],17.)
        self.assertEqual([r["space_m3"] for r in z["coverage"]],[0,0,7,1])
        self.assertAlmostEqual(z["rows"][-1]["allocated_m3"],.25,places=12)
        self.assertEqual(len(z["detail"]),6)
        self.assertTrue(all(row["mesh"] for row in z["overlaps"]))

    def test_triple_crossing_is_independent_of_axis_order(self):
        original=[((-3,-1,-1),(6,2,2)),((-1,-3,-1),(2,6,2)),((-1,-1,-3),(2,2,6))]
        for sequence in (original,list(reversed(original))):
            z=U.measure({i:box(i,*geometry) for i,geometry in zip((8,29,2),sequence)})
            self.assertEqual(z["summary"]["gross_m3"],72.)
            self.assertEqual(z["summary"]["union_m3"],56.)
            self.assertEqual(z["summary"]["pair_sum_m3"],24.)
            self.assertEqual(z["summary"]["pair_excess_m3"],8.)
            for row in z["rows"]:
                self.assertAlmostEqual(row["allocated_m3"],56/3)
                self.assertAlmostEqual(row["exclusive_m3"],16.)

    def test_oriented_intersection_and_translation(self):
        # Two squares with a common centre and 45 degree relative orientation.
        # The diagonal square cuts a right isosceles triangle off each corner.
        def rotate(angle):
            c,s=math.cos(angle),math.sin(angle)
            return lambda p:(512.5+p[0]*c-p[1]*s,-910.23+p[1]*c+p[0]*s,487+p[2])
        a=box(1,(-1,-1,-1),transform=rotate(.43))
        b=box(2,(-1,-1,-1),transform=rotate(.43+math.pi/4))
        z=U.measure({2:b,1:a})
        hit=z["overlaps"][0]
        self.assertAlmostEqual(hit["volume_m3"],2*(4-2*(2-math.sqrt(2))**2),places=8)
        self.assertLess(math.dist(hit["center_local_m"],(512.5,-910.23,487)),1e-9)

    def test_sloped_cap_uses_true_native_geometry(self):
        a=[(0,0,0),(2,0,0),(2,2,0),(0,2,0)]
        cell=U.solid(1,a,[(x,y,2+x/2)for x,y,z in a])
        self.assertAlmostEqual(cell.volume,10)
        z=U.measure({1:cell,2:box(2,(0,0,2))})
        self.assertAlmostEqual(z['summary']['union_m3'],16)
        self.assertAlmostEqual(z['summary']['deduction_m3'],2)

    def test_face_edge_point_are_not_positive_overlap(self):
        first=box(1)
        for shift in [(2,0,0),(2,2,0),(2,2,2),(2-1e-9,0,0),(2.1,0,0)]:
            z=U.measure({1:first,2:box(2,shift)})
            self.assertEqual(z["overlaps"],[])
            self.assertAlmostEqual(z["summary"]["union_m3"],16.)
            self.assertEqual(len(z["contacts"]),int(shift[0]<=2))

    def test_disjoint_focus_and_invalid_rings_stop(self):
        with self.assertRaises(ValueError):
            U.measure({1:box(1),2:box(2,(3,0,0))},focus=[1,2])
        for ring in [[(0,0,0),(0,0,0),(0,1,0)],
                     [(0,0,0),(3,0,0),(1,.2,0),(3,2,0),(0,2,0)],
                     [(0,0,0),(1,1,0),(0,1,0),(1,0,0)],
                     [(0,0,0),(1,0,0),(0,1,math.inf)]]:
            with self.assertRaises(ValueError):
                U.solid(1,ring,[(x,y,z+2) for x,y,z in ring])

    def test_dense_limit_never_returns_partial_results(self):
        with patch.object(U,"_MAX_TERMS",2),self.assertRaises(ValueError):
            U.measure({i:box(i) for i in range(1,5)})
        with patch.object(U,"_MAX_COST",100),self.assertRaises(ValueError):
            U.measure({i:box(i) for i in range(1,4)})

    def test_integer_cell_oracle_and_equal_shares(self):
        for seed in range(60):
            randomizer=random.Random(seed)
            truth={}
            solids={}
            for i in range(1,randomizer.randint(4,9)):
                point=[randomizer.randint(-3,3) for _ in range(3)]
                size=[randomizer.randint(1,5) for _ in point]
                solids[i]=box(i,point,size)
                for cube in product(*(range(x,x+n) for x,n in zip(point,size))):
                    truth.setdefault(cube,[]).append(i)
            hist=Counter(len(row) for row in truth.values())
            out=U.measure(solids)
            self.assertAlmostEqual(out["summary"]["union_m3"],len(truth))
            for row in out["coverage"]:
                self.assertAlmostEqual(row["space_m3"],hist[row["multiplicity"]])
            for row in out["rows"]:
                shared=math.fsum(1/len(v) for v in truth.values() if row["id"] in v)
                self.assertAlmostEqual(row["allocated_m3"],shared)

    def test_identity_not_name_governs_exclusions(self):
        base=M.training("yunxiu_air")
        ids={r["id"]:{} for r in base["spec"]["airways"]}
        self.assertEqual(Q._scope(base,{},ids),("yunxiu_air",{239,240,241}))
        fake=dict(base,name="云岫-通风教学",pin="0"*64)
        self.assertEqual(Q._scope(fake,{},ids),("network",set()))
        with self.assertRaises(ValueError):
            Q._scope(base,{},dict(list(ids.items())[:-1]))
        with self.assertRaises(ValueError):
            Q._scope(dict(base,name="伪造"),{},ids)


if __name__=="__main__":
    unittest.main()
