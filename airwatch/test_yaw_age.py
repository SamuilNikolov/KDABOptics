import json
import unittest

import numpy as np

from . import optical_guard as guard
from . import yaw_age_floor as f
from . import yaw_age_trials as t
from .yaw_age_sizes import bands,severity
from .test_anchor import empty
from .test_rebound import track


class AllowanceTests(unittest.TestCase):
    def test_posthoc_strata_and_overstatement(self):
        size = np.array([11.,25.,44.9,45.])
        labels = bands(size,np.array([-2.,-1.,1.,2.]))
        np.testing.assert_equal(labels['near'],[False,True,True,False])
        np.testing.assert_equal(labels['medium'],[False,True,True,False])
        d = np.array([10.,13.,23.,-11.,-11.])
        scores = dict(current=np.array([0.,0.,19.,-12.,-12.]),
                      verified=np.array([1,1,1,1,0],bool))
        np.testing.assert_equal(severity(d,np.array([2,1,2]),scores),[[13.,4.,11.]])

    def test_fresh_seeds_and_rotation(self):
        name = t.clips('test')[0]
        seed = t.SETS['test'][1]
        size,dt,sign = t.design('test',seed,name)
        self.assertTrue(10.<=size<=65. and -3.<=dt<=3.)
        with self.assertRaises(ValueError):
            t.design('dev',seed,name)
        a,b = t.rotations(np.arange(16.),6.,name,seed,sign)
        self.assertEqual(a[3],0.)
        self.assertTrue(.05<=sign*a[-1]<=.25)
        self.assertEqual(b[-1],a[-1])
        self.assertTrue((abs(b)<=abs(a)).all())

    def test_signed_geometry_allowance(self):
        old,_ = f.prior()
        z = f.prepare(track(-25.,0.),empty(12),np.array([12]),old)
        self.assertEqual(z['features'].shape,(12,50))
        cost = z['budgets']['angle']-z['angle']
        np.testing.assert_allclose(cost[:4],8.)
        np.testing.assert_allclose(cost[4:],30.)
        self.assertTrue(np.all(z['budgets']['wide']>=z['budgets']['envelope']))
        self.assertTrue(np.all(z['expanded']>=z['scale']))

    def test_grouped_invariant_to_arbitrary_group_number(self):
        x = np.c_[np.sin(np.arange(90)),np.arange(90)]
        y = (x[:,0]+1.)**2
        ix = np.arange(90)//5
        a = f.grouped(x,y,ix)
        b = f.grouped(x,y,100-ix)
        np.testing.assert_allclose(a['coef'],b['coef'],atol=1.e-9)
        self.assertTrue(np.isfinite(a['coef']).all())
        with self.assertRaises(ValueError):
            f.grouped(x,y,ix*0)

    def test_frozen_limits_are_prefix_only(self):
        spec = json.loads(f.MODEL.read_text())
        old = f.validate(spec)
        rows = track(60.,0.)
        def run(r):
            z = f.prepare(r,empty(len(r)),np.array([len(r)]),old)
            return f.limits(z,old,spec,0)
        full = run(rows)
        short = run(rows[:8])
        np.testing.assert_equal(set(full),set(f.METHODS)|{'prior'})
        rows[:,[2,9]] += 5000.
        moved = run(rows)
        for key in full:
            np.testing.assert_allclose(full[key][:8],short[key])
            np.testing.assert_allclose(full[key],moved[key])
        spec['weights']['physics']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            f.validate(spec)

    def test_prior_agrees_and_discontinuity_clears_context(self):
        spec = json.loads(f.MODEL.read_text())
        old = f.validate(spec)
        rows = track(-50.,.2)
        rows[6,1] = 1.
        z = f.prepare(rows,empty(12),np.array([12]),old)
        z2 = f.prepare(rows,empty(12),np.array([6,6]),old)
        np.testing.assert_allclose(z['features'],z2['features'])
        packed = guard.inputs(rows,empty(12),np.array([12]))
        prior = guard.limits(packed,guard.validate(old),old,0)['retrained']
        np.testing.assert_allclose(f.limits(z,old,spec,0)['prior'],prior)
