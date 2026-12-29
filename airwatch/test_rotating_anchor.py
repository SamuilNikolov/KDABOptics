import csv
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from .rotating_anchor import batch,restore,bounded


class CalibrationTests(unittest.TestCase):
    def test_frozen_offsets_ignore_reference_truth(self):
        model=restore(json.dumps(dict(mean=[0.]*6,spread=[1.]*6,
                   coefficients=[[0.,0.]]*6,offset=[.1,-.1])))
        lens=SimpleNamespace(center=np.array([100.,80.]),f=300.)
        p=np.array([[90.,81.,92.,84.,20.,10.]])
        np.testing.assert_array_equal(model.predict(p,lens,'anchor'),p[:,:2])
        np.testing.assert_array_equal(model.predict(p,lens,'offset'),[[92.,80.]])

    def test_projection_is_diagnostic_only(self):
        lens=SimpleNamespace(project=lambda target:(target[:,:2],np.array([False,True])))
        hit=dict(anchor_px=(5.,4.),center_px=(2.,2.),width_px=8.,height_px=7.)
        track=SimpleNamespace(matches=[(i,hit,hit) for i in (2,3)])
        group=SimpleNamespace(lenses=[lens,lens],tracks={3:track})
        with patch('airwatch.rotating_anchor.px.proximity',return_value=np.ones(2,bool)):
            a,inside,_=batch(group,3,0,None,1.,None,lambda t:np.ones((len(t),3)))
            b,_,_=batch(group,3,0,None,1.,None,lambda t:np.zeros((len(t),3)))
        self.assertEqual(a[1].tolist(),[2,3])
        self.assertEqual(a[2].shape,(2,6))
        np.testing.assert_array_equal(a[3],np.zeros((2,2)))
        np.testing.assert_array_equal(inside,a[-1])
        np.testing.assert_array_equal(a[2],b[2])
        empty,_,_=batch(group,None,0,None,1.,None,None)
        self.assertEqual(empty[2].shape,(0,6))

    def test_comparison_totals(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'rotating_anchor.csv').open() as f:
            rows={(r['method'],r['group'],r['condition']):r for r in csv.DictReader(f)}
        self.assertEqual(len(rows),54)
        self.assertEqual({k[0] for k in rows},set(bounded.RULES))
        for (m,g,c),r in rows.items():
            def n(k):
                return int(r[k])
            self.assertEqual(n('ticks'),131*n('recordings'))
            self.assertEqual(n('scheduled'),256*n('recordings'))
            self.assertTrue(n('far')<=n('shared_ticks')<=n('supported')<=n('ticks'))
            self.assertTrue(n('false_direction')+n('unresolved')<=n('shared')<=n('usable')<=n('scheduled'))
            for field in ('shared','shared_ticks'):
                self.assertEqual(n(field),int(rows['anchor',g,c][field]))
            for sign in ('plus','minus'):
                self.assertTrue(n(sign+'15')<=n(sign+'25')<=n(sign+'40')<=n('shared'))
            if g=='all':
                for sub in ('sky','config'):
                    for k in ('scheduled','usable','shared','shared_ticks','ticks','supported','far',
                              'false_direction','unresolved','minus25','plus25'):
                        self.assertEqual(n(k),sum(int(x[k]) for (method,group,_),x in rows.items()
                                                  if method==m and group==sub))
