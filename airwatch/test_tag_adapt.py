import copy
import json
import unittest

import numpy as np

from . import tag_adapt as m
from .tag_adapt_results import collapse
from . import tag_transfer_trials as t
from .rebound import FEATURES,POLICIES,prefixes
from .test_rebound import track


def sample(rows):
    x = np.zeros((len(rows),len(POLICIES),len(FEATURES)))
    for i,a in prefixes(rows):
        x[i] = a.astype('<f4')
    return m.prepare(rows,x,np.array([len(rows)]))


class TagAdaptTests(unittest.TestCase):
    def test_pooled_denominators_and_overlapping_failures(self):
        def case(flags):
            return {'k':(1.,dict(triplets=np.ones(3),control=np.array(flags),
                                 eligible=np.full(3,2),supported=np.array(flags)))}
        _,z = collapse([case([1,1,0]),case([0,1,1])])['k']
        self.assertEqual(z['triplets'].sum(),3)
        self.assertEqual(z['eligible'].sum(),12)
        self.assertEqual(z['control'].sum(),3)
        self.assertEqual(z['supported'].sum(),4)

    def test_known_two_levels(self):
        x = track(47.,.3)
        for n in range(6,13):
            v = dict(zip(m.COLUMNS,m.statistics(x[None,:n])[0],strict=True))
            self.assertAlmostEqual(v['step'],47.)
            self.assertAlmostEqual(v['pre'],4.)
            self.assertAlmostEqual(v['post'],n-4.)
            self.assertAlmostEqual(v['trim'],0.)
            self.assertAlmostEqual(v['split'],0.)
        x[-1,3] += 8.
        self.assertGreater(m.statistics(x[None])[0,3],0.)

    def test_causality_and_time_origin(self):
        x = track(35.,0.)
        x[:,3] += np.linspace(-1.,1.,len(x))**2
        a = sample(x[:8])
        x[8:,3] -= 1000.
        x[:,[2,9]] += 17.
        b = sample(x)
        self.assertEqual(a['features'].shape,(8,59))
        self.assertTrue(a['active'][-1])
        np.testing.assert_allclose(a['features'],b['features'][:8],atol=1.e-7)
        for k in m.COLUMNS:
            np.testing.assert_allclose(a['v'][k],b['v'][k][:8],atol=1.e-7)

    def test_no_cross_history(self):
        rows = np.vstack((track(-80.,0.),track(40.,0.)))
        rows[:,1] = 0.
        selected = np.zeros(len(rows),bool)
        selected[-1] = True
        ns = np.array([12,0,12])
        v = m.histories(rows,ns,selected)
        self.assertAlmostEqual(v['step'][-1],40.)
        selected[14] = True
        with self.assertRaises(ValueError):
            m.histories(rows,ns,selected)
        rows[12,1] = 1.
        with self.assertRaises(ValueError):
            m.histories(rows,np.array([24]),selected)

    def test_fixed_profile_and_dynamic_clocks(self):
        dt = np.arange(-4.,7.)
        e = dt+10.
        z = np.ones_like(dt)
        tags = t.tags(e,z,dt,.30*(dt>=0.),np.random.default_rng(7))
        self.assertEqual(tuple(tags),t.CASES)
        np.testing.assert_allclose(tags['rise']+tags['fall'],2*e+.35)
        np.testing.assert_allclose(tags['jump']-tags['ms50'],.30*(dt>=0.))
        self.assertEqual(np.count_nonzero(tags['burst']!=tags['ms50']),3)
        with self.assertRaises(ValueError):
            t.tags(e,z,dt[::-1],z,np.random.default_rng(7))
        with self.assertRaises(ValueError):
            t.design('fit',847008,t.clips('train')[0])

    def test_frozen_model_and_guard(self):
        model = m.validate(json.loads(m.MODEL.read_text()))
        q = sample(track(35.,0.))
        limits = m.apply(q,model,'common')
        self.assertEqual(tuple(limits),m.METHODS)
        for v in limits.values():
            self.assertTrue(np.isfinite(v).all())
            self.assertTrue((v[~q['active']]==0.).all())
        self.assertTrue((abs(limits['guard'])<=abs(q['r'])).all())
        bad = copy.deepcopy(model)
        bad['weights']['adaptive']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            m.validate(bad)
        with self.assertRaises(ValueError):
            m.apply(q,model,'oracle')
