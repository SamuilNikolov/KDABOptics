import unittest

import numpy as np

from .clock_window import CLOCK,COST,SPEED,GRID,MINIMUM,prepare,bounds,infer,detect,minimum_distance
from .sight_envelope import limits


class ClockWindowTests(unittest.TestCase):
    def test_nearest_and_trim_against_dense_minima(self):
        rng = np.random.default_rng(47)
        times = np.arange(-1.,4.,1/30.)
        t = np.arange(10)/5
        mask = rng.random(len(times))>.13
        w = prepare(t,times,mask)
        x = rng.uniform(0.,43.,(3,*w.valid.shape))
        ref = bounds(w,x)
        dense = np.linspace(-CLOCK,CLOCK,10001)
        for i,ok in enumerate(w.valid):
            if ok.sum()<MINIMUM:
                self.assertTrue(np.isnan(ref['nearest'][:,i]).all())
                continue
            lag = abs(w.relative[i,ok]-dense[:,None])
            nearest = lag.argmin(axis=1)
            for c in range(3):
                raw = x[c,i,ok]-SPEED*lag
                oracle = np.min(raw[np.arange(len(dense)),nearest])
                self.assertLessEqual(ref['nearest'][c,i],oracle+1.e-8)
                self.assertLess(oracle-ref['nearest'][c,i],.01)
                ordered = np.sort(raw,axis=1)
                for k,q in [('trim2',-3),('trim5',-6)]:
                    best = ordered[:,q].min()
                    self.assertLessEqual(ref[k][c,i],best+1.e-8)
                    self.assertLessEqual(best-ref[k][c,i],COST+1.e-8)

    def test_reproduce_single_exposure(self):
        t = np.array([.154,.36,.56,.76])
        f = np.arange(-.25,1.25,1/30.)
        rays = np.array([[[0.,1.,0.],[.6,.8,0.]] for _ in f])
        rng = np.random.default_rng(46)
        w = prepare(t,f,np.ones(len(f),bool))
        p = rng.uniform(-1000.,1000.,(4,len(t),3))
        result = bounds(w,minimum_distance(w,rays,p))['single']
        old,_ = limits(p,rays[w.first],np.ones((len(t),2),bool),f[w.first]-t)['clock']
        np.testing.assert_allclose(detect(t,result,12)[0],old,atol=1.e-8)

    def test_large_shift_and_two_bad_exposures(self):
        times = np.arange(-.3,1.,1/30)
        frames = [dict(t=t,observations=[dict(eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.])]) for t in times]
        t = np.array([0.,.2,.4])
        p = np.tile([25.,1400.,0.],(1,len(t),1))
        w,x = infer(t,p,np.zeros(3),frames)
        self.assertTrue((w.release>=t+CLOCK).all())
        self.assertEqual(detect(t,x['single'],12)[1][0],-1)
        self.assertEqual(detect(t,x['nearest'],12)[1][0],2)
        for j in (9,10):
            frames[j]['observations'][0]['ray_enu'] = [1.,0.,0.]
        _,y = infer(t,p,np.zeros(3),frames)
        self.assertTrue(np.all(y['trim2']<=25.))
        self.assertTrue(np.all(y['trim5']<=y['trim2']))

    def test_empty_exposures_abstain(self):
        t = np.array([.15,.35,.55])
        f = np.arange(0.,1.,.03)
        frames = [dict(t=v,observations=[]) for v in f]
        w,x = infer(t,np.zeros((1,3,3)),np.zeros(3),frames)
        self.assertTrue(all(np.isnan(z).all() for z in x.values()))
        with self.assertRaises(ValueError):
            prepare(t,f[:20],np.ones(20,bool))
        frames[0]['observations'] = [dict(eye_enu=[0.,1.,0.],ray_enu=[0.,1.,0.])]
        with self.assertRaises(ValueError):
            infer(t,np.zeros((1,3,3)),np.zeros(3),frames)
