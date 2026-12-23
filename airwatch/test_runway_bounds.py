import unittest

import numpy as np

from . import runway_bounds as model


EYE = np.array([1416.,414.,18.])


class RunwayTests(unittest.TestCase):
    def test_true_points_inside_with_angular_error_and_unknown_runway(self):
        rng = np.random.default_rng(910)
        for o,a,length in model.runways.values():
            for width in model.WIDTHS:
                n = 500
                p = o+np.outer(rng.uniform(0.,length,n),a)
                p += np.outer(rng.uniform(-width,width,n),[a[1],-a[0],0.])
                p[:,2] += rng.uniform(-2.,250.,n)
                u = (p-EYE)/np.linalg.norm(p-EYE,axis=1,keepdims=True)
                right = np.cross(u,rng.normal(size=u.shape))
                right /= np.linalg.norm(right,axis=1,keepdims=True)
                angle = np.radians(rng.uniform(-model.ANGLE,model.ANGLE,(n,1)))
                r = u*np.cos(angle)+right*np.sin(angle)
                result = model.solve(EYE,r[:,None],np.ones((n,1),bool))
                truth = model.components(p,EYE)
                j = model.WIDTHS.index(width)
                self.assertTrue(np.all(result.lower[j:]<=truth+1.e-7))
                self.assertTrue(np.all(result.upper[j:]>=truth-1.e-7))
                self.assertTrue(np.all(np.diff(result.count,axis=0)>=0))

    def test_signed_timing_and_abstention(self):
        o,a,length = model.runways['07R']
        p = o+a*650.
        u = (p-EYE)/np.linalg.norm(p-EYE)
        t = np.arange(6)*.2
        rays = np.broadcast_to(u,(6,1,3))
        ok = np.ones((6,1),bool)
        ok[2] = False
        bounds = model.solve(EYE,rays,ok)
        self.assertTrue(np.isnan(bounds.lower[:,2]).all())
        points = np.broadcast_to(p+200.*u,(1,len(t),3))
        lo,hi = model.compare(bounds,points,EYE,t*0.,'clock')
        self.assertEqual(model.first_signed(t,lo,hi)[0,0,0],5)
        self.assertEqual(model.first_signed(t,-hi,-lo)[0,0,0],5)
        lo[:,:,4] = -1.
        hi[:,:,4] = 1.
        self.assertEqual(model.first_signed(t,lo,hi)[0,0,0],-1)

    def test_no_direction_and_unbounded(self):
        o,a,_ = model.runways['07L']
        rays = np.array([[[0.,0.,1.]]])
        for x in (o+1000.*a,EYE):
            b = model.solve(x,rays,np.ones((1,1),bool))
            self.assertTrue(np.isnan(b.upper).all())
            self.assertFalse(b.count.any())
        with self.assertRaises(ValueError):
            model.solve(EYE,2.*rays,np.ones((1,1),bool))

    def test_distractor_widens_hull(self):
        o,a,_ = model.runways['07L']
        p = o+np.outer([400.,2300.],a)
        rays = (p-EYE)/np.linalg.norm(p-EYE,axis=1,keepdims=True)
        both = model.solve(EYE,rays[None],np.ones((1,2),bool))
        target = model.components(p,EYE)
        self.assertTrue((both.lower[:,0,None]<=target).all())
        self.assertTrue((both.upper[:,0,None]>=target).all())
        self.assertTrue((both.count>=2).all())
