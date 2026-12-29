import unittest
import numpy as np

from .turn_fit import FITS, FPS, REASONS, fit, scores, wrapped


class TurnTests(unittest.TestCase):
    def test_constant_acceleration(self):
        t=np.arange(181)/FPS
        positions=np.stack((5.+10.*t,2.*t**2,3.*t),axis=1)[None]
        ticks=np.array([120,150,180])
        for name in ('curve2','curve4'):
            out=fit(positions,ticks,name)
            np.testing.assert_allclose(out.state[0,:,0],positions[0,ticks],atol=1.e-8)
            np.testing.assert_allclose(out.state[0,:,1,1],4.*t[ticks],atol=1.e-8)
        for name,delay in [('line1',.5),('line2',1.)]:
            out=fit(positions,ticks,name)
            np.testing.assert_allclose(out.state[0,:,1,1],4.*(t[ticks]-delay))

    def test_future_and_missing(self):
        positions=np.zeros((2,181,3))
        positions[1,120]=np.nan
        for name in FITS:
            positions[0,121:]=1.e6
            a=fit(positions,np.array([120]),name)
            self.assertEqual(a.status[1,0],REASONS.index('no_observation'))
            self.assertTrue(np.isnan(a.state[1]).all())
            np.testing.assert_allclose(a.state[0],0.)
            self.assertEqual(a.samples[0,0],FITS[name][0]+1)
        positions[1,110,1]=np.nan
        with self.assertRaises(ValueError):
            fit(positions,np.array([120]),'line2')

    def test_lag_and_course(self):
        self.assertEqual(wrapped(358.),-2.)
        def state(deg):
            a=np.radians(deg)
            return np.array([[[0.,0.,0.],[20.*np.sin(a),20.*np.cos(a),0.]]])
        err=scores(state(-2.)[None],state(2.),np.array([4.]),65.)
        self.assertAlmostEqual(err[0,0,5],1.)
        self.assertAlmostEqual(err[0,0,6],63.)
        reverse=scores(state(2.)[None],state(-2.),np.array([-4.]),65.)
        self.assertAlmostEqual(reverse[0,0,5],1.)
        slow=scores(state(2.)[None],state(-2.),np.array([0.]),65.)
        self.assertTrue(np.isnan(slow[0,0,5]))

    def test_source_integrity(self):
        p=np.ones((1,120,3))
        with self.assertRaises(ValueError):
            fit(p,np.array([119]),'curve4')
        with self.assertRaises(ValueError):
            fit(p,np.array([120]),'line1')
