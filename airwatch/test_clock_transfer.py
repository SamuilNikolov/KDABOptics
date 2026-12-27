import unittest

import numpy as np

from . import clock_transfer as model


class ClockTransferTests(unittest.TestCase):
    def test_pair_gradient(self):
        rng = np.random.default_rng(35)
        z,y = rng.normal(size=(2,12,2))
        def penalty(v,a):
            dz,da = v[:,0]-v[:,1],a[:,0]-a[:,1]
            return .12*np.hypot(1.,dz)+.7*np.hypot(.25,da)
        grad = model.pair_gradient(z,y)
        eps = 1.e-6
        delta = np.array([eps,0.])
        np.testing.assert_allclose(grad[:,0],(penalty(z+delta,y)-penalty(z-delta,y))/(2*eps),
                                   atol=1.e-8)
        np.testing.assert_allclose(grad[:,1],(penalty(z,y+delta)-penalty(z,y-delta))/(2*eps),
                                   atol=1.e-8)
        np.testing.assert_allclose(grad,-model.pair_gradient(z[:,::-1],y[:,::-1]))

    def test_pair_filtering(self):
        a = dict(index=np.array([1,2,4]),signature=np.zeros((3,5)),
                 verified=np.array([True,True,True]),y=np.arange(3.))
        b = dict(a,signature=a['signature'].copy(),verified=np.array([True,True,False]))
        b['signature'][0,4] = .05
        i,j = model.pairs(a,b)
        np.testing.assert_array_equal(i,[1])
        np.testing.assert_array_equal(j,[1])
        with self.assertRaises(ValueError):
            model.pairs(a,dict(b,y=np.zeros(3)))

    def test_source_and_assignment(self):
        study = model.study
        for split,other in (('fit',study.previous),('partial',study)):
            role,start,n = study.SETS[split]
            for name in study.clips(role):
                for seed in (start,start+n-1):
                    a = study.design(split,seed,name)
                    b = other.design('fit' if split=='fit' else 'switch',seed,name)
                    self.assertEqual(a,b)
                    self.assertTrue(10.<=a[0]<=210. and .1<=a[2]<=4.8)
                with self.assertRaises(ValueError):
                    study.design(split,start+n,name)

    def test_identical_pair_no_penalty(self):
        n = 24
        x = np.random.default_rng(123).normal(size=(n,model.WIDTH))
        a = dict(index=np.arange(n),signature=np.ones((n,5)),x=x,
                 y=-np.arange(n,dtype=float),level=np.full(n,-125.),speed=np.full(n,46.),
                 verified=np.ones(n,bool))
        f = dict(design=x,speed=a['speed'],level=a['level'])
        pred = [model.predict(f,model.fit(a,a,k)) for k in ('pooled','paired')]
        np.testing.assert_allclose(pred[0],pred[1],atol=1.e-6)
        self.assertEqual(model.sample(a,a,'alternate')[0]['x'].shape,(n,model.WIDTH))

    def test_compact_mask(self):
        z = np.ones((1,model.WIDTH))
        w = dict(center=np.zeros(model.WIDTH),sd=np.ones(model.WIDTH),compact=True)
        x = model.normalized(z,w)
        np.testing.assert_array_equal(x[:,:model.delay.screen.BASE],1.)
        np.testing.assert_array_equal(x[:,model.delay.screen.BASE:],0.)

    def test_sequential_examples(self):
        from . import clock_transfer_stream as stream
        def run(m,amount,age):
            r, = stream.Replay('DEMO',method=m).run(stream.demos.demo(amount,age))
            return r
        miss = run('paired',-160.,2.8)
        self.assertIsNone(miss['estimate_m'])
        self.assertEqual(miss['direction'],'unresolved')
        self.assertEqual(run('pooled',-210.,2.8)['direction'],'behind')
        self.assertEqual(run('strong',0.,6.)['direction'],'behind')
        self.assertEqual(run('paired',0.,6.)['direction'],'unresolved')
        self.assertEqual(run('paired',110.,.8)['direction'],'ahead')
