import unittest

import numpy as np

from .rate_trial import change,decisions,score


class RateTrials(unittest.TestCase):
    def setUp(self):
        self.n = 7
        self.v = np.tile([0.,50.,3.],(self.n,1))
        self.ray = np.tile([0.,1.,0.],(self.n,1))
        self.right = np.tile([1.,0.,0.],(self.n,1))
        self.t = np.arange(self.n)*.2
        self.fits = {(i,1.):dict(status='estimated',track='a',eye_enu=[0.,0.,0.],
                                ray_enu=self.ray[i],rate_rad_s=[0.,.003],
                                available_s=float(t+.5),span_m=1000.)
                     for i,t in enumerate(self.t)}

    def shift(self,case,sign=1):
        return change(self.v,self.v-1.,self.ray,self.right,case,sign)

    def comparisons(self,case):
        return list(decisions(self.fits,1.,1000.*self.ray,self.v+self.shift(case)))

    def test_interventions(self):
        turned = self.v+self.shift('course5')
        np.testing.assert_allclose(np.degrees(np.arctan2(turned[:,0],turned[:,1])),5.)
        np.testing.assert_allclose(np.linalg.norm(turned,axis=1),np.linalg.norm(self.v,axis=1))
        np.testing.assert_allclose(self.shift('speed10',-1),-10.*self.ray)
        np.testing.assert_allclose(self.shift('lag200'),-1.)
        np.testing.assert_allclose(self.shift('climb2')[:,2],2.)

    def test_radial_blindness(self):
        for case in ('nominal','radial10','speed10'):
            hits = self.comparisons(case)
            self.assertEqual(len(hits),2*self.n)
            self.assertEqual([i for i,s,_,_,v in hits if v is None],[0,0,1,1])
            for _,_,_,delta,_ in hits:
                np.testing.assert_allclose(delta,[0.,0.],atol=1.e-10)

    def test_lock_reset(self):
        self.fits[2,1.]['track'] = 'b'
        self.fits[4,1.]['span_m'] = None
        votes = [(i,k) for i,k,_,_,v in self.comparisons('side5') if v is not None]
        self.assertEqual(votes,[(5,'reported'),(6,'reported')])

    def test_support_audit(self):
        labels = {k:'verified' for k in self.fits}
        labels[1,1.] = 'wrong'
        rows = list(score(self.t,.4,1.6,np.tile([5.,0.],(self.n,1)),labels,1.,
                          self.comparisons('side5')))
        self.assertEqual(len(rows),6)
        for r in rows:
            self.assertEqual((r['opportunities'],r['verified'],r['late']),(5,4,1))
            self.assertTrue(r['first_unverified'])
            self.assertIsNone(r['verified_s'])
            self.assertAlmostEqual(r['settled_s'],.9)
            self.assertAlmostEqual(r['error_p95'],0.)

    def test_no_retroactive_credit(self):
        labels = {k:'verified' for k in self.fits}
        labels[3,1.] = 'unknown'
        rows = list(score(self.t,.6,2.,np.tile([5.,0.],(self.n,1)),labels,1.,
                          self.comparisons('side5')))
        for r in rows:
            self.assertTrue(r['early'] and r['pending_early'])
            self.assertEqual(r['settled_votes'],1)
            self.assertTrue(r['settled_unverified'])
            self.assertIsNone(r['settled_s'])
            self.assertEqual(r['opportunities'],r['verified']+r['unverified']+r['late']+r['withheld'])
