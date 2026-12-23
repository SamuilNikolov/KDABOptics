from copy import deepcopy
import unittest

from . import attitude_weather as sim,attitude_report as report,check_attitude as check
from .test_pose_campaign import fixture


class WeatherReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = sim.evaluate(*fixture(),73)
        cls.plan = dict(arms=dict(sim.clips()),shifts=sim.pose.MAGNITUDES,thresholds=sim.THRESHOLDS)

    def test_quiet_control_at_exact_response(self):
        data = deepcopy(self.rows)
        k = 'nominal','heading_deg',20.,'level',10.
        def hit():
            return next((x,r) for key,x,r in report.score(data) if key==k)
        x,r = hit()
        self.assertTrue(x['accurate'])
        ctrl = next(a for a in data if not a['amount'] and a['field']==k[1] and
                    a['condition']==k[0] and a['threshold']==k[4] and a['method']==k[3])
        ctrl['verified_mask'] &= ~(1<<r['alert_index'])
        self.assertFalse(hit()[0]['paired'])

    def test_summary_and_damage(self):
        entries = ((dict(clip=k),self.rows) for _ in range(2) for k in self.plan['arms'])
        data = list(report.summary(entries,self.plan))
        self.assertEqual(check.reconcile(data,self.plan,2),9216)
        with self.assertRaises(ValueError):
            check.reconcile(data[1:],self.plan,2)
        saved = data[0]['verified_votes']
        data[0]['verified_votes'] = 100000
        with self.assertRaises(ValueError):
            check.reconcile(data,self.plan,2)
        data[0]['verified_votes'] = saved
        data[0]['gained'] = 8
        with self.assertRaises(ValueError):
            check.reconcile(data,self.plan,2)
