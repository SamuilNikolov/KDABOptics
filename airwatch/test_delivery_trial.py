import unittest

from .delivery_replay import arrivals
from .delivery_trial import trial
from .test_arrival import frame,report


class DeliveryTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        frames = [frame(i/30,0.)['data'] for i in range(300)]
        reports = [report(i/5,0.,25. if i>=20 else 0.)['data'] for i in range(50)]
        cls.events = arrivals(frames,reports,'instant',0)
        cls.labels = {f['t']:{1:'sim'} for f in frames}

    def test_latency_and_window_end_censoring(self):
        first = trial(self.events,250,5,4.,10.,'A','sim',self.labels)
        self.assertIsNotNone(first['alert_s'])
        self.assertAlmostEqual(first['alert_s']-first['measurement_s'],.25,delta=.011)
        cutoff = 4.+first['measurement_s']+.1
        late = trial(self.events,250,5,4.,cutoff,'A','sim',self.labels)
        self.assertIsNone(late['alert_s'])
        self.assertEqual(late['measurement_s'],first['measurement_s'])
        self.assertGreater(late['late_alarms'],0)

    def test_missing_identity_is_not_credited(self):
        row = trial(self.events,250,5,4.,10.,'A','other',self.labels)
        self.assertIsNone(row['alert_s'])
        self.assertGreater(row['wrong_link'],0)
        self.assertEqual(row['reports_released'],50)
