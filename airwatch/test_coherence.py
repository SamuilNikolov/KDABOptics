import unittest

import numpy as np

from . import coherence as m
from . import coherence_report as r


def fixture(n=110):
    rng = np.random.default_rng(44)
    x = rng.normal(size=(n,3,3,len(m.FIELDS)))
    for k,v in [('speed',50.),('active',1.),('link',1.),('early',0.),('information',1.),
                ('coverage',.8),('sigma',3.)]:
        x[...,m.FIELDS.index(k)] = v
    x[...,m.FIELDS.index('raw')] = np.array([0.,40.,-40.])+rng.normal(size=(n,3,3))*5.
    return x


class ScreenTests(unittest.TestCase):
    def test_calibration_ties_survive_batch_shape(self):
        a = fixture(240)
        cal = a[110:]
        for name,(score,cut) in m.train(a[:110],cal).items():
            solo = score(m.inputs(cal[:,:,0]))
            joint = score(m.inputs(cal))[:,:,0]
            np.testing.assert_array_equal(solo,joint,err_msg=name)
            self.assertTrue(((joint>cut).sum(axis=0)<=1).all())

    def test_budget(self):
        x = np.arange(300,dtype=float).reshape(100,3)
        active = np.ones_like(x,bool)
        active[:50] = False
        threshold = m.cutoff(x,active)
        self.assertEqual(threshold,296.)
        self.assertTrue(((active & (x>threshold)).sum(axis=0)<=1).all())
        self.assertEqual(m.cutoff(x,np.zeros_like(active)),float('-inf'))
        with self.assertRaises(ValueError):
            m.cutoff(x,active,1.)

    def test_no_label_leak(self):
        a = fixture()
        models = m.train(a[:50],a[50:])
        b = a.copy()
        for key in ('link','early','latency'):
            b[...,m.FIELDS.index(key)] = 1000.
        for (name,first),(other,second) in zip(m.screens(a,models),m.screens(b,models),strict=True):
            self.assertEqual(name,other)
            np.testing.assert_array_equal(first,second)
        for key in ('camera_mps','information','opt_after','opt_before','lever','coverage'):
            b[...,m.FIELDS.index(key)] += 10.
        np.testing.assert_array_equal(m.design(m.inputs(a),False),m.design(m.inputs(b),False))

    def test_orientation(self):
        a = fixture()
        flipped = a.copy()
        for key in ('raw','velocity','camera_mps','age_change','gap','opt_before','opt_after',
                    'speed_change'):
            flipped[...,m.FIELDS.index(key)] *= -1.
        np.testing.assert_array_equal(m.design(m.inputs(a)),m.design(m.inputs(flipped)))

    def test_denominators(self):
        a = fixture(1)
        a[...,m.FIELDS.index('raw')] = [20.,40.,-40.]
        a[0,0,0,m.FIELDS.index('link')] = 0
        a[0,1,1,m.FIELDS.index('early')] = 1
        a[0,1,2,m.FIELDS.index('link')] = 0
        a[0,2,1,m.FIELDS.index('raw')] = 46.
        flags = np.ones((1,3,3),bool)
        flags[:,1:,0] = False
        out = m.evaluate(a,flags,np.array([40]))
        self.assertEqual(out['false'].sum(),1)
        self.assertEqual(out['retained'].sum(),4)
        self.assertEqual(out['paired'].sum(),2)
        self.assertEqual(out['within5'].sum(),1)

    def test_block_pairing(self):
        key = (0,'original','false')
        a = {key:np.ones(len(r.run.CASES),int)}
        b = {key:np.zeros(len(r.run.CASES),int)}
        row = next(r.summarize([a,b],[{}]))
        self.assertEqual(row['count'],1)
        self.assertEqual(row['paired_se_pp'],0)
        self.assertEqual(row['total'],2*r.BLOCK*len(r.run.base.VIEWS))
