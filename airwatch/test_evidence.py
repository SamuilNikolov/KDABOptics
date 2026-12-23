import unittest
import numpy as np
from .evidence import Cohort, innovation
from .integrity import Integrity
from .test_integrity import observation,packet


class EvidenceTests(unittest.TestCase):
    def test_unrelated_track_loss_preserves_singleton_proof(self):
        c = Integrity()
        g = Cohort(['A','B'])
        for i in range(14):
            t = i*.2
            obs = [observation(1,-4),observation(2,4)]
            if i==10:
                obs.pop()
            if i==13:
                obs.pop(0)
            feed = dict(A=packet(t,-40),B=packet(t,4))
            result = g.step(t,obs,feed,c.step(t,obs,feed))
            if 9<=i<13:
                self.assertEqual(result['status'],'set_mismatch')
                self.assertEqual(result['isolated_tracks'],[1])
            if i==13:
                self.assertNotEqual(result['status'],'set_mismatch')

    def test_no_lock_displacement(self):
        c = Integrity()
        g = Cohort(['A','B'])
        for i in range(13):
            t = i*.2
            obs = [observation(1,-4),observation(2,4)]
            feed = dict(A=packet(t,40),B=packet(t,48))
            checks,scene = c.frame(t,obs,feed)
            self.assertEqual(scene['status'],'no_lock')
            result = g.step(t,obs,feed,checks)
        self.assertEqual(result['status'],'set_mismatch')
        self.assertFalse(result['report_jumps'])

    def test_dropout_cannot_vote(self):
        c = Integrity()
        g = Cohort(['A','B'])
        for i in range(12):
            t = i*.2
            obs = [observation(1,-4)]
            feed = dict(A=packet(t,50))
            checks = c.step(t,obs,feed)
            self.assertEqual(g.step(t,obs,feed,checks)['status'],'partial_unavailable')
        self.assertEqual(g.step(4.,[],{},[])['status'],'all_unavailable')

    def test_report_prediction(self):
        path = [(i*.2,np.array([i*3.,40.+i,0])) for i in range(8)]
        self.assertIsNone(innovation(path))
        shifted = [(t,p+([50.,-10.,20.] if t>=1 else np.zeros(3))) for t,p in path]
        jump = innovation(shifted)
        np.testing.assert_allclose(jump['delta_enu_m'],[50,-10,20])
        self.assertEqual(jump['onset_s'],1.)
        self.assertIsNone(innovation(shifted[:6]+path[6:]))

    def test_range_change_needs_both_sources(self):
        for moves in [True,False]:
            c = Integrity()
            g = Cohort(['A'])
            for i in range(12):
                t = i*.2
                obs = observation(1,0)
                distance = 1200 if i>=9 else 1000
                d = distance if moves else 1000
                obs.update(visual_model='C172P',metric=dict(enu_m=[0,d,0],range_m=d,ellipsoid_m=0))
                feed = dict(A=dict(t=t,enu=np.array([0.,distance,0.])))
                checks = c.step(t,[obs],feed)
                result = g.step(t,[obs],feed,checks)
            self.assertEqual(result['status'],'set_compatible')
            jump = result['report_jumps']['A']
            self.assertEqual(jump['radial_change_supported'],not moves)

    def test_coherent_unique_updates(self):
        c = Integrity()
        g = Cohort(['A'])
        obs = [observation(1,0)]
        feed = dict(A=packet(0.,25))
        for t in [0.,.01,.02,.03]:
            result = g.step(t,obs,feed,c.step(t,obs,feed))
        self.assertEqual(result['status'],'awaiting_cohort')
        self.assertEqual(g.ages,{1:1})
