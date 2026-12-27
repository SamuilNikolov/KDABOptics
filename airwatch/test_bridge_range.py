import json
import unittest

import numpy as np

from . import bridge_range as model
from . import bridge_range_results as results
from . import bridge_range_stream as replay
from . import bridge_mix_results as mix
from .test_relative_clock import track


class RangeTests(unittest.TestCase):
    def test_lag_mixture(self):
        u = np.array([0.,.70,.95,1.])
        np.testing.assert_allclose([mix.study.mixed_age(v) for v in u],[.1,.6,2.8,3.6])
        with self.assertRaises(ValueError):
            mix.study.mixed_age(-.1)
        masks = dict(mix.masks())
        np.testing.assert_equal(sum(masks[k].astype(int) for k in
                                    ('low_draw','middle_draw','above_draw')),np.ones(10800))
        for name in mix.study.clips('test'):
            v = [mix.study.design(split,873002,name) for split in ('uniform','tail')]
            self.assertEqual(v[0][:2],v[1][:2])
        for name in mix.study.clips('train'):
            a = mix.study.design('fit',867001,name)
            b = model.base.study.design('fit',867001,name)
            self.assertEqual(a[1:],b[1:])
            self.assertAlmostEqual((a[0]-60.)/50.,(b[0]-25.)/20.)

    def test_merge_drops_indices(self):
        a = {k:np.array([1.]) for k in ('level','speed','midpoint','design','x','index')}
        b = dict(y=np.array([-5.]),verified=np.array([True]))
        f,t = model.merge((a,b),(a,b))
        self.assertNotIn('index',f)
        np.testing.assert_equal(t['y'],[-5.,-5.])

    def test_model_and_cutoffs(self):
        spec = model.validate(json.loads(model.MODEL.read_text()))
        a,b,c = [spec['weights'][k]['free']['reg']['n'] for k in model.SOURCES]
        self.assertEqual(c,a+b)
        for k in model.METHODS:
            for band in results.BANDS:
                r = [results.radius(spec,k,source,band) for source in results.CALIBRATIONS]
                self.assertEqual(r[-1],max(r[:2]))
        spec['cuts']['wide']['wide_elapsed']['group'] = -1.
        with self.assertRaises(ValueError):
            model.validate(spec)

    def test_conservative(self):
        f = dict(level=np.array([-80.,-35.]),edge=np.array([-20.,-10.]),unit=np.ones(2))
        a,b = replay.conservative(f,np.array([-100.,-15.]),2.,20.)
        np.testing.assert_equal(a,[-120.,-37.])
        np.testing.assert_equal(b,[-18.,5.])

    def test_replay(self):
        def run(d,age):
            return list(replay.Replay('DEMO').run(replay.demo(d,age)))
        self.assertFalse(run(0.,2.8))
        self.assertFalse(run(-110.,.8))
        hit, = run(-160.,1.8)
        self.assertAlmostEqual(hit['comparison_s'],8.2)
        self.assertEqual(hit['direction'],'behind')
        self.assertAlmostEqual(hit['estimate_m'],-144.56,delta=.1)
        self.assertLess(hit['interval_m'][0],-160.)
        self.assertGreater(hit['interval_m'][1],-160.)
        self.assertEqual(run(110.,.8)[0]['direction'],'ahead')
        with self.assertRaises(ValueError):
            run(220.,.8)

    def test_directional_control_and_support(self):
        f = dict(index=np.array([0,2,5]),issued=np.isin(np.arange(30),[0,2,5]))
        p = np.array([-40.,-50.,-60.])
        t = dict(y=np.array([0.,-50.,-60.]),verified=np.ones(3,bool))
        t['low'] = t['high'] = t['y']
        flags = mix.previous.flags(f,t)
        row,counts = mix.diagnostics(f,t,flags,p,np.ones(10,bool),p-10.,p+10.)
        self.assertEqual(row['covered'],2)
        self.assertEqual(row['wrong'],1)
        self.assertEqual(row['precise'],1)
        self.assertEqual(row['raw_control'],1)
        self.assertEqual(mix.differences(counts,counts,np.ones(10,bool))['control_pp'],0.)

    def test_split_bounds(self):
        ranges = []
        for split,(role,start,n) in model.broad.SETS.items():
            names = model.broad.clips(role)
            for j,(lo,hi) in enumerate(model.broad.BINS):
                size,_,age = model.broad.design(split,start+j,names[0])
                self.assertTrue(lo<=size<=hi and .1<=age<=2.8)
            with self.assertRaises(ValueError):
                model.broad.design(split,start+n,names[0])
            r = set(range(start,start+n))
            self.assertTrue(all(not r.intersection(old) for old in ranges))
            ranges.append(r)

    def test_fixed_response(self):
        rows,_ = track(n=16,shift=-60.)
        def inputs(rows):
            return model.base.screen.prior.api.transport.features(rows,np.array([len(rows)]))
        q = inputs(rows)
        rows[5:,3] -= 80.
        x = inputs(rows)
        a,b = model.context(q['x']),model.context(x['x'])
        np.testing.assert_allclose(a,b,atol=1.e-8)
        w = model.base.huber(a,np.linspace(-30.,25.,len(a)))
        for slope in model.SLOPES.values():
            f = dict(midpoint=q['level'],x=q['x'])
            p = model.fixed_response(f,w,slope)
            r = model.fixed_response(dict(f,midpoint=q['level']-80.),w,slope)
            np.testing.assert_allclose(r-p,-80.*slope)

    def test_groups_and_shapes(self):
        self.assertEqual(len(set(model.METHODS)),25)
        with self.assertRaises(ValueError):
            model.context(np.zeros((2,33)))
        with self.assertRaises(ValueError):
            model.validate(dict(version=-1))

    def test_empty_candidate_set(self):
        x = np.empty((0,model.base.band.WIDTH))
        self.assertEqual(model.context(x).shape,(0,len(model.CONTEXT)*3))
