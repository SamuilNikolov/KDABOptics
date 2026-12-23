import unittest

from flight import Fleet
from .phase_campaign import measure
from .phase_report import aggregate,strata,summarize


class PhaseReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = dict(actor='DA42',phase='crosswind',condition='larger_noise',hz=5,seed=0)
        obs = measure(Fleet(),spec)
        cls.rows = {r['case']:dict(spec,**r,**obs['reference'],control=obs['rows'][0])
                    for r in obs['rows']}

    def test_false_alarm_in_control_does_not_count_as_positive(self):
        row = self.rows['side25']
        summary = aggregate([row])
        self.assertEqual(summary['optical_alerts'],1)
        self.assertEqual(summary['optical_quiet'],0)
        self.assertEqual(summary['optical_paired'],0)
        self.assertEqual(summary['scaled_paired'],1)
        self.assertEqual(summary['scaled_common'],0)
        self.assertEqual(summary['scaled_gained'],0)
        self.assertIsNone(summary['optical_delay_s_p50'])

    def test_off_time_trajectory_alert_is_not_localization(self):
        r = dict(self.rows['side25'],adaptive_aligned=False)
        result = aggregate([r])
        self.assertEqual(result['adaptive_alerts'],1)
        self.assertEqual(result['adaptive_paired'],0)
        self.assertEqual(result['adaptive_lost'],1)
        self.assertIsNone(result['adaptive_error_m_p50'])
        c = dict(r['control'],early_step=True)
        self.assertEqual(aggregate([dict(r,control=c)])['adaptive_common'],0)

    def test_ramp_and_control(self):
        self.assertNotIn('adaptive_paired',aggregate([self.rows['drift2']]))
        self.assertNotIn('scaled_paired',aggregate([self.rows['noisy']]))
        self.assertIn('scaled_paired',aggregate([self.rows['drift2']]))

    def test_scopes_use_only_matched_noise(self):
        row = self.rows['up10']
        self.assertEqual(len(list(summarize([row]))),1)
        other = dict(row,condition='matched',range_m=1000.,aspect_deg=30.,bank_deg=-12.)
        self.assertIn('1_to_2km',strata(other))
        self.assertIn('side',strata(other))
        self.assertIn('banked',strata(other))
        self.assertEqual(len(list(summarize([other]))),len(strata(other)))
