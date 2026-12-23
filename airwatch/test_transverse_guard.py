import unittest

from flight import Fleet
from .phase_inputs import scenario
from .phase_replay import block
from .support_replay import audit
from .transverse_guard import screen


def peak(predicted=23.,measured=25.,diff=2.,score=8.,scatter=1.):
    return dict(noise_m=1.5,scatter=scatter,transverse_supported=True,
                visual=dict(status='available',magnitude_m=measured,score=score,
                            projected_report_m=predicted,vector_difference_m=diff))


class TransverseGuardTests(unittest.TestCase):
    def test_nominal_and_missing(self):
        self.assertTrue(screen(peak(),None)['supported'])
        self.assertFalse(screen(dict(peak(),transverse_supported=False),1.)['supported'])
        self.assertEqual(screen(dict(visual=dict(status='broken_link')),None)['status'],'broken_link')
        self.assertEqual(screen(peak(0.,0.,0.,0.),None)['status'],'weak_projected_step')

    def test_disagreement_in_the_observed_plane(self):
        self.assertEqual(screen(peak(diff=9.),1.)['status'],'direction_or_size_conflict')
        self.assertEqual(screen(peak(2.,24.,23.,5.),1.)['status'],'weak_projected_step')
        self.assertEqual(screen(peak(12.,8.,4.,4.1),2.)['status'],'weak_optical_step')

    def test_noise_scale_increases_only_report_term(self):
        r = screen(peak(score=5.,scatter=2.),1.2)
        self.assertAlmostEqual(r['visual_score'],25./(25.-1.5**2+3.**2)**.5)
        self.assertEqual(r,screen(peak(score=5.),2.))
        self.assertFalse(screen(peak(8.,8.,.5,4.5),2.)['supported'])
        with self.assertRaises(ValueError):
            screen(peak(),.5)

    def test_reconstructs_only_recorded_peaks(self):
        # This development example motivated the extra guard. It is not a holdout.
        s = scenario(Fleet(),'B739','rotation',5,0,'short_memory')
        row, = block(s,5,1,('radial150',))
        self.assertTrue(row['adaptive_support'])
        self.assertEqual(audit(s,5,1,row)['status'],'weak_projected_step')
        self.assertIsNone(audit(s,5,1,dict(row,adaptive_support=False)))
        for k,v in [('adaptive_s',.123456),('adaptive_scale',99.),('adaptive_error_m',-1.)]:
            with self.subTest(field=k),self.assertRaises(ValueError):
                audit(s,5,1,dict(row,**{k:v}))

    def test_lateral_reproduced_across_rates(self):
        fleet = Fleet()
        for hz in (1,2,5,10):
            s = scenario(fleet,'DA42','crosswind',hz,0,'matched')
            row, = block(s,hz,1,('side25',))
            self.assertTrue(audit(s,hz,1,row)['supported'])
