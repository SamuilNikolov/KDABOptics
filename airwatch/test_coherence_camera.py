import unittest

import numpy as np

from . import coherence_camera as c
from .test_coherence import fixture


class CameraContrastTests(unittest.TestCase):
    def test_geometry_partition(self):
        sizes = np.array(c.run.base.SIZES)
        g = dict(c.groups(np.array([.095,.10,.11,.14,.15,.18]),sizes))
        self.assertEqual([g[k].sum() for k in list(g)[:4]],[6,1,3,2])
        np.testing.assert_array_equal(sum(list(g.values())[1:4]),np.ones(6))
        np.testing.assert_array_equal(sum(list(g.values())[4:]),np.ones(6))
        with self.assertRaises(ValueError):
            list(c.groups(np.full(6,np.nan),sizes))

    def test_outcome_partition(self):
        data = fixture(5)
        data[0,1,2,c.model.FIELDS.index('active')] = 0
        sizes = np.full(5,40)
        active = c.model.field(data,'active')>0
        released = active.copy()
        released[1] = False
        result = c.metrics(data,sizes,released)
        self.assertEqual(result['absent'].sum(),1)
        self.assertEqual(result['abstained'].sum(),9)
        np.testing.assert_array_equal(sum(result[k].astype(int) for k in
                                      ['released','absent','abstained']),np.ones_like(active,int))
        with self.assertRaises(ValueError):
            c.metrics(data,sizes,np.ones_like(active))

    def test_same_counts_different_outcomes(self):
        counts = np.zeros((len(c.run.CASES),2,4),int)
        counts[0,0] = [5,5,3,3]
        key = (0,'paired','all')
        rows = list(c.summarize([{key:(10,counts)}]))
        self.assertEqual(rows[0]['arm'],'forward')
        self.assertEqual(rows[0]['delta_pp'],0.)
        self.assertEqual(rows[0]['fusion_only'],3)
        self.assertEqual(rows[0]['paired_se_pp'],'')
        with self.assertRaises(ValueError):
            list(c.summarize([{key:(10,counts)},{key:(20,counts)}]))

    def test_opposite_changes(self):
        n = len(c.run.CASES)
        a = np.zeros((n,3,4),int)
        a[0,0] = [1,2,1,0]
        b = a.copy()
        b[0,0] = [2,1,0,1]
        key = (1,'released','all')
        row = next(c.summarize([{key:(10,a)},{key:(10,b)}]))
        self.assertEqual(row['arm'],'control')
        self.assertEqual(row['delta_pp'],0.)
        self.assertEqual(row['paired_se_pp'],10.)
        self.assertEqual(row['total'],20)
