import unittest

import numpy as np

from .age_provenance import Tags
from .association_streams import projected
from .association_trials import trials,summarize
from .report_association import closest,winner,match,infer,METHODS


class Association(unittest.TestCase):
    def setUp(self):
        self.t=np.array([[2.,3.,4.,5.,6.,10.,11.,12.,13.,14.]])
        self.x=np.zeros((1,10,2,2,3))
        self.x[:,:,:,0,0]=30.*self.t[...,None]
        self.x[:,:,:,1,0]=30.
        self.x[:,:,1,0,0]+=120.
        self.p=self.x[:,:,0,0].copy()
        self.v=self.x[:,:,0,1].copy()
        self.keep=np.ones_like(self.t,dtype=bool)
        self.tags=Tags(0.,1,0.,0.)

    def solve(self,method,shift=0.):
        p=self.p.copy()
        p[:,5:,0]+=shift
        return infer(self.x,p,self.v,self.t,self.keep,[1.,0.,0.],method,self.tags)

    def test_ties(self):
        d=np.array([[0.,10.],[100.,101.],[100.,111.],[np.nan,np.inf]])
        np.testing.assert_array_equal(closest(d,100.),[[0,0],[0,0],[1,0],[0,0]])
        with self.assertRaises(ValueError):
            winner(np.ones((1,5,2),bool))

    def test_first_gate(self):
        self.p[:,:5,0]-=80.01
        for method in METHODS:
            result=self.solve(method,120.)
            self.assertEqual(result.opening[0],-1)
            self.assertEqual(result.late[0],-1)
            self.assertFalse(result.used.any())

    def test_majority_counts_slots_even_on_loss(self):
        self.keep[:,[0,1,5,6,7]]=False
        result=self.solve('locked')
        self.assertEqual(result.opening[0],0)
        self.assertEqual(result.late[0],-1)
        self.assertEqual(result.used.sum(),3)
        self.keep[:,2]=False
        self.assertEqual(self.solve('locked').opening[0],-1)

    def test_displacement_at_neighbor(self):
        result=self.solve('nearest',120.)
        self.assertEqual(result.late[0],1)
        self.assertTrue(result.evidence.classify()['inside'][0])
        bad=np.zeros_like(result.used)
        bad[:,:,1]=True
        counts=summarize(result,bad,120.)
        self.assertEqual((counts['wrong'],counts['clears_wrong'],counts['precise']),(1,1,0))
        self.assertEqual(self.solve('locked',120.).evidence.lower[0],120.)
        self.assertEqual(self.solve('motion',120.).late[0],-1)
        self.assertEqual(self.solve('continuity',120.).late[0],0)

    def test_range_and_margin(self):
        self.assertEqual(self.solve('nearest',60.).late[0],-1)
        self.assertEqual(self.solve('nearest',-150.).late[0],0)
        self.assertEqual(self.solve('radius',-150.).late[0],-1)

    def test_course_gate(self):
        self.x[:,:,1,0,1]=31.
        self.assertEqual(self.solve('motion',120.).late[0],0)
        self.x[:,:,1,0,1]=0.
        self.x[:,:,1,1,0]=10.
        self.assertEqual(self.solve('motion',120.).late[0],0)
        self.x[:,5:,0,1,1]=13.
        self.assertEqual(self.solve('continuity',120.).late[0],-1)
        self.assertEqual(self.solve('locked',120.).late[0],0)

    def test_hidden_swap_audits_same_id(self):
        self.x[:,5:]=self.x[:,5:,::-1].copy()
        result=self.solve('locked')
        bad=np.zeros_like(result.used)
        bad[:,5:,0]=True
        counts=summarize(result,bad,0.)
        self.assertEqual((counts['wrong_same'],counts['alerts_wrong']),(1,1))
        self.assertEqual(self.solve('nearest').late[0],1)

    def test_slow_ineligible(self):
        self.x[:,5:,0,1,0]=5.
        result=self.solve('locked')
        self.assertTrue(result.evidence.classify()['missing'][0])
        self.assertEqual(result.late[0],0)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            self.solve('oracle')
        with self.assertRaises(ValueError):
            match(self.x,self.p,self.v,self.t,'locked')
        self.t[:,3]=7.
        with self.assertRaises(ValueError):
            self.solve('nearest')

    def test_projected_restarts(self):
        item=projected('restart',394)
        stats={k[3]:v for k,v in trials(item,[120]) if k[2]=='fresh'}
        self.assertGreater(stats['locked']['opened'],200)
        self.assertEqual(stats['locked']['linked'],0)
        self.assertGreater(stats['nearest']['wrong'],200)
        self.assertEqual(stats['nearest']['wrong'],stats['nearest']['linked'])

    def test_projected_swap(self):
        item=projected('swap',394)
        stats={k[3]:v for k,v in trials(item,[0]) if k[2]=='fresh'}
        self.assertGreater(stats['locked']['wrong_same'],200)
        self.assertGreater(stats['nearest']['changed'],200)
        self.assertEqual(stats['nearest']['wrong'],0)
