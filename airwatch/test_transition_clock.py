import csv
from pathlib import Path
import unittest

import numpy as np

from .sparse_epochs import estimate
from .transition_clock import METHODS,auxiliary,classify,evaluate,plans


class TransitionTests(unittest.TestCase):
    def test_schedules(self):
        a=list(plans())
        self.assertEqual(len({r[3] for r in a}),37)
        for event,m,span,offsets in a:
            self.assertEqual(len(offsets),5)
            self.assertEqual(offsets[-1],0 if event=='recovery' else m)
            for x in offsets[-span:]:
                self.assertEqual(x,offsets[-1])
            if span<5:
                self.assertNotEqual(offsets[-1-span],offsets[-1])

    def test_transition(self):
        d=np.array([[0,0,0,0,40],[0,0,0,40,40],[40,40,40,40,0],[0,0,0,0,0]],float)
        zero=np.zeros_like(d)
        ok=np.ones_like(d,dtype=bool)
        ok[-1,-1]=False
        answer=evaluate(d,zero+30,ok,zero,zero,zero)[-1]
        np.testing.assert_array_equal(answer,[
            [0,0,1,2,2,2],[0,0,1,2,1,1],[1,1,0,2,2,2],[0,3,3,3,3,3]])
        self.assertEqual(METHODS,('agree2','tag_gate','current_only','confirm','adjacent','either'))

    def test_sparse_compatibility(self):
        rng=np.random.default_rng(455)
        for fault in ('sparse','outage','last_early','last_late','verified','shared'):
            v=rng.uniform(10,70,(50,5))
            d=rng.normal(0,12,v.shape)
            ok=v>14.
            ok[:,:3]=True
            t=rng.uniform(-.2,0,v.shape)
            p=rng.random(v.shape)
            w=auxiliary(p,rng.uniform(-1,1,v.shape),rng.random(v.shape),ok,fault)
            lo,hi,*_=evaluate(d,v,ok,t,p,w)
            np.testing.assert_allclose(np.column_stack((lo,hi)),estimate(d,v,ok,t,p,w)[1]['agree2'])

    def test_boundary(self):
        a=np.array([-25.,-21.,-19.,0.,20.,np.nan])
        np.testing.assert_array_equal(classify(a,a+5),[-1,2,0,0,1,3])
        with self.assertRaises(ValueError):
            classify(a+5,a)

    def test_paired_changes(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'transition_clock.csv').open() as f:
            rows={(r['fault'],r['event'],r['shift_m'],r['opportunities'],r['method']):r
                  for r in csv.DictReader(f)}
        self.assertEqual(len(rows),1332)
        for key,row in rows.items():
            base=rows[(*key[:4],'agree2')]
            for k in ('correct','wrong'):
                self.assertEqual(int(row[k]),int(base[k])+int(row['add_'+k])-int(row['lose_'+k]))
            self.assertEqual(sum(int(row[k]) for k in ('correct','wrong','unresolved','missing')),2832)
            if key[-1] in ('current_only','confirm','either'):
                self.assertEqual(int(row['missing']),557)
