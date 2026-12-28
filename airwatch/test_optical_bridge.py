import unittest

import numpy as np

from .association_streams import projected
from .association_trials import trials
from .optical_bridge import bridge,restore


class Bridge(unittest.TestCase):
    def setUp(self):
        self.t=np.arange(150)/10.
        x=np.zeros((len(self.t),2,2,3))
        x[:,:,0,1]=30.*self.t[:,None]
        x[:,:,1,1]=30.
        x[:,1,0,0]=100.
        self.x=x

    def test_exclusive_and_prefix(self):
        x=self.x.copy()
        x[80:]=x[80:,::-1].copy()
        x[80:100]=np.nan
        for short in (False,True):
            m=bridge(self.t,x,short=short)
            np.testing.assert_array_equal(m[:112],bridge(self.t[:112],x[:112],short=short))
            self.assertTrue(np.all(m[80:100]==-1))
            np.testing.assert_array_equal(m[-1],[1,0])
            np.testing.assert_allclose(restore(x,m)[100:],self.x[100:])

    def test_unresolved(self):
        x=self.x.copy()
        x[80:,1]=x[80:,0]
        self.assertTrue(np.all(bridge(self.t,x)[80:]==-1))
        x=self.x.copy()
        x[:,1,0,0]=15.
        x[80:,0,0,0]=8.
        x[80:,1]=np.nan
        self.assertTrue(np.all(bridge(self.t,x)[80:]==-1))

    def test_expired(self):
        self.x[80:106,0]=np.nan
        self.assertTrue(np.all(bridge(self.t,self.x)[80:,0]==-1))

    def test_unobservable_substitution(self):
        # A different object exactly on the predicted path is indistinguishable.
        x=self.x.copy()
        x[80:,1]=x[80:,0]
        x[80:,0]=np.nan
        self.assertEqual(bridge(self.t,x)[-1,0],1)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            bridge(self.t[::-1],self.x)
        with self.assertRaises(ValueError):
            restore(self.x,np.full(self.x.shape[:2],2))

    def test_replay_swap(self):
        item=projected('swap',394)
        for short in (False,True):
            stats={k[4]:v for k,v in trials(item,[0,120],repair=True,short=short)
                   if k[2]=='jitter'}
            self.assertGreater(stats[0]['changed'],200)
            self.assertEqual(stats[0]['wrong'],0)
            self.assertEqual(stats[0]['clear_clean'],stats[0]['changed'])
            self.assertEqual(stats[120]['ahead_clean'],stats[0]['changed'])
