import unittest
import numpy as np

from .check_pair_motion import load, summary, guard
from .pair_guard import check_continuity, check_closure
from .pair_motion import intersect, motion
from .pair_trials import GRID, RADIUS, series, observations, replay, score


class IntersectionTest(unittest.TestCase):
    def setUp(self):
        self.a=np.array([20.,-100.,8.])
        self.b=np.array([-80.,150.,22.])
        self.p=np.array([[-800.,10.,54.],[-700.,5.,48.],[-610.,3.,42.]])
        self.u=replay.unit(self.p-self.a)
        self.v=replay.unit(self.p-self.b)

    def test_exact_no_runway_prior(self):
        for a,u,b,v in [(self.a,self.u,self.b,self.v),
                        (self.b,self.v,self.a,self.u)]:
            result=intersect(a,u,b,v)
            self.assertTrue(np.all(result.valid))
            np.testing.assert_allclose(result.midpoint,self.p,atol=1.e-8)
            np.testing.assert_allclose(result.separation,0.,atol=1.e-8)

    def test_degeneracies(self):
        for b,v in [(self.a,self.u),(self.b,self.u),(self.b,-self.u),
                    (self.b,-self.v),(self.a,self.v)]:
            result=intersect(self.a,self.u,b,v)
            self.assertFalse(result.valid.any())
            self.assertTrue(np.isnan(result.midpoint).all())
        result=intersect(self.a,self.u,self.b+[0,0,50],self.v)
        self.assertFalse(result.valid.any())

    def test_malformed(self):
        with self.assertRaises(ValueError):
            intersect(self.a,2*self.u,self.b,self.v)
        with self.assertRaises(ValueError):
            intersect(self.a,self.u,self.b,self.v,min_angle_deg=0)
        with self.assertRaises(ValueError):
            motion(self.p,.1,radius=1)

    def test_broadcast_and_fit(self):
        t=GRID
        points=np.stack((-1800+55*t+t*t,2*t-5,50.-3.*t),axis=1)
        u=replay.unit(points-self.a)
        v=np.broadcast_to(replay.unit(points-self.b),(4,len(t),3))
        bad=np.zeros(len(t),dtype=bool)
        bad[62]=True
        xyz,speed,ok,audit=series(self.a,u,np.ones_like(bad),bad,self.b,v)
        self.assertEqual(xyz.shape,(4,131,3))
        self.assertTrue(ok.all())
        self.assertEqual(audit.sum(),4*(2*RADIUS+1))
        np.testing.assert_allclose(xyz[0],points[RADIUS:-RADIUS],atol=1.e-7)
        np.testing.assert_allclose(speed[3,:,0],55.+2*replay.QUERIES,atol=1.e-7)
        np.testing.assert_allclose(speed[2,:,2],-3.,atol=1.e-7)
        xyz2,_,_,_=series(self.a,u,np.ones_like(bad),~bad,self.b,v)
        np.testing.assert_array_equal(xyz,xyz2)

    def test_missing_center_and_long_gap(self):
        points=np.tile(np.array([1.,2.,3.]),(len(GRID),1))
        points[30]=np.nan
        points[60:85]=np.nan
        est,_,ok=motion(points,.1)
        self.assertFalse(ok[30-RADIUS])
        self.assertFalse(ok[60-RADIUS:85-RADIUS].any())
        self.assertTrue(np.isnan(est[~ok]).all())
        _,keep,_=observations(np.array([.3,.4,1.]),self.u,np.ones(3,bool))
        self.assertFalse(keep[3])

    def test_identity_not_a_filter(self):
        rows=len(replay.QUERIES)
        xyz=np.zeros((1,rows,3))
        v=np.full_like(xyz,50.)
        ok=np.ones((1,rows),bool)
        axis=np.array([1.,0.,0.])
        draw=replay.randomize('independent','development')
        points=np.zeros((*draw[0].shape,3))
        clean=score((xyz,v,ok,~ok),draw,points,axis)
        bad=score((xyz,v,ok,ok),draw,points,axis)
        self.assertEqual(clean['scored'],bad['scored'])
        self.assertGreater(clean['accurate_shifts'],0)
        self.assertEqual(bad['accurate_shifts'],0)

    def test_published_counts(self):
        dev,test=load('development'),load('evaluation')
        self.assertFalse({r['view'] for r in dev}&{r['view'] for r in test})
        self.assertIsNone(summary(test,'center',1)['mae_along_m'])
        self.assertEqual(summary(test,'center',style='wrong_b')['accurate_shifts'],0.)
        self.assertGreater(summary(test,'age')['false_controls'],.45)

    def test_jump_checks(self):
        t=GRID
        smooth=50*t+1.5*t*t
        switched=smooth+45*(t>8.)
        empty=np.full_like(t,np.nan)
        p=np.stack([smooth,switched,empty])
        velocity=np.broadcast_to(50+3*t,p.shape)
        np.testing.assert_array_equal(check_continuity(p),[True,False,False])
        np.testing.assert_array_equal(check_closure(p,velocity),[True,False,False])

    def test_guard_subsets(self):
        self.assertEqual(len(guard('development')),14*11*6*3)
        self.assertEqual(len(guard('evaluation')),10*11*6*3)
