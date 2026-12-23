import unittest

import numpy as np

from .kinematic_closure import History,contrasts,matrix,measure


class ClosureTests(unittest.TestCase):
    def test_coherent_and_incoherent(self):
        t = np.linspace(1001.,1008.,36)+.01*np.cos(np.arange(36))
        velocity = np.column_stack((np.ones(36)*12.,t-1000.,6.-.3*(t-1000.)))
        position = matrix(t)@velocity+[150.,200.,-10.]
        for v in measure(t,position,velocity).values():
            np.testing.assert_allclose(v,0.,atol=1.e-10)
        for v in measure(t,position,velocity+[6.,0.,-3.]).values():
            np.testing.assert_allclose(v,[6.,0.,-3.],atol=1.e-10)
        for v in measure(t,position+np.outer(t,[0.,5.,7.]),velocity).values():
            np.testing.assert_allclose(v,[0.,-5.,-7.],atol=1.e-10)

    def test_integration_and_weighted_variance(self):
        t = np.linspace(143.,147.,21)
        a,w = contrasts(t)
        np.testing.assert_allclose(a@t,(t**2-t[0]**2)/2.,atol=1.e-9)
        cov = 9.*.9**(abs(t[:,None]-t)/.2)+.25**2*(a@a.T)
        variance = {k:v@cov@v for k,v in w.items()}
        for name in ('endpoints','linear'):
            self.assertLess(variance['correlated'],variance[name])

    def test_history_resets(self):
        h = History()
        p,v = [0.,1000.,0.],[1.,2.,3.]
        for i in range(36):
            out = h.push(i*.2,p,v)
            self.assertEqual(set(out),{n for n in [20,35] if i>=n})
        self.assertFalse(h.push(7.2,p,None))
        for i in range(20):
            self.assertFalse(h.push(7.4+.2*i,p,v))
        self.assertFalse(h.push(11.6,p,v))
        with self.assertRaises(ValueError):
            h.push(11.6,p,v)
        with self.assertRaises(ValueError):
            matrix([0.,.2,.51])
