import unittest

import numpy as np

from .age_profile import basis,contrasts
from .age_results import ratio,train,compare
from .age_profile import METHODS
from .matched_age_trials import matched
from .test_velocity_fit import fixture


def turn(stale):
    # Velocity v=[40, 2*t, 0]. The camera observes current physical motion.
    t = np.arange(-5.,7.)
    ages = t-.5*(t>0.)*int(stale)
    v = np.column_stack((40.+0.*ages,2.*ages,0.*ages))
    p = np.column_stack((40.*t,800.+t*t,0.*t))
    perpendicular = np.column_stack((p[:,1],-p[:,0],0.*t))
    perpendicular /= np.linalg.norm(perpendicular,axis=1)[:,None]
    views = [(a,b,1.) for a,b in zip(t,perpendicular)]
    return dict(before=6,speed=40.),dict(n=12,estimate_m=-20.),dict(
        fixes=list(zip(t,p,v)),views=views,eye=[0.,0.,0.])


class AgeTests(unittest.TestCase):
    def test_paired_statistics_and_role(self):
        self.assertEqual(ratio([1,2],[2,4]),(50.,0.))
        self.assertEqual(ratio([1,0],[1,1]),(50.,50.))
        self.assertEqual(ratio([0,0],[0,0]),('',''))
        with self.assertRaises(ValueError):
            train([dict(seed=796005,name='held')])

    def test_ties_and_missing_responses(self):
        spec = dict(inputs=list(METHODS),model=dict(
            mean=[0.]*5,sd=[1.]*5,coef=[1.]*5,intercept=0.))
        event = dict(values=dict.fromkeys(METHODS,0.),qualified=True)
        r = dict(out=dict(age=event,spatial=event))
        for _,row in compare(r,spec,'spatial'):
            self.assertEqual((row['fp'],row['tp'],row['rank'],row['pairs']),(0,0,.5,1))
        r['out']['age'] = dict(values=None,qualified=False)
        for _,row in compare(r,spec,'spatial'):
            self.assertEqual(row['pairs'],0)

    def test_integral_and_causality(self):
        t = np.array([-2.,-1.,0.,.7,2.])
        knots = np.array([-1.,0.,.5])
        b,integral = basis(t,knots)
        self.assertTrue((integral[2]==0.).all())
        derivative = (basis(t+1.e-6,knots)[1]-basis(t-1.e-6,knots)[1])/2.e-6
        np.testing.assert_allclose(b,derivative,atol=1.e-6)
        a,b,c = turn(False)
        original = contrasts(a,b,c)
        c['fixes'].append(None)
        c['views'].append(None)
        for _,pos,_ in c['fixes'][6:12]:
            pos[:] = 100000.
        self.assertEqual(contrasts(a,b,c),original)

    def test_straight_track_has_no_velocity_information(self):
        a,b,c = fixture(-1.,bias=0.,size=22.5)
        a.update(speed=45.)
        result = contrasts(a,b,c)
        for score in result.values():
            self.assertAlmostEqual(score,0.,places=7)

    def test_turn_and_age_polarity(self):
        fresh = contrasts(*turn(False))
        old = contrasts(*turn(True))
        for key in fresh:
            self.assertGreater(fresh[key],0.,key)
            self.assertLess(old[key],0.,key)

    def test_identical_along_shortfall_and_exact_chord_limit(self):
        axis = np.array([[1.,0.,0.],[0.,1.,0.]])
        current = dict(axis=axis,point=axis,velocity=40.*axis,pulse=np.arange(2))
        old = dict(current,point=axis-[[0.,0.,0.],[.3,20.,.2]],velocity=39.*axis)
        delta,items = matched(current,old,axis)
        np.testing.assert_array_equal(delta,[0.,-20.])
        np.testing.assert_allclose(items['chord']['point'],items['age']['point'])
        np.testing.assert_allclose(items['spatial']['velocity'],items['chord']['velocity'])
        np.testing.assert_allclose(items['spatial']['point'][1],[0.,-19.,0.])
