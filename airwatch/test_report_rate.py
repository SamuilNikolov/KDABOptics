"""Exercise slow data sources using the real frame and packet comparator."""
import unittest

from sitegeo import llh
from .integrity import Feed,stream
from .test_integrity import observation
from .cadence_report import aggregate


def replay(hz,setting,skip=(),change=8):
    feed = Feed()
    for i in range(16*hz):
        t = i/hz
        if t in skip:
            continue
        x,y,h = llh([0 if t<change else 25.,1500,0])
        feed.add(dict(id='A',t=t,lon=float(x),lat=float(y),h=float(h)))
    frames = [dict(t=i/30,observations=[observation(1,0)]) for i in range(480)]
    return list(stream(frames,feed,report_hz=setting))


class ReportRateTests(unittest.TestCase):
    def test_missing_evidence_and_zero_delay(self):
        blank = dict(prior=False,usable=0,pre_alarm=0,wrong_link=0,unverified_link=0,late_alarm=0,
                     alert_s=None,uncorrected_s=None,gap_s=None,error_m=None,recovery_s=None)
        result = aggregate([blank,dict(blank,prior=True,usable=2,alert_s=0.,uncorrected_s=0.)])
        self.assertEqual(result['windows'],2)
        self.assertEqual(result['no_evidence'],1)
        self.assertEqual(result['alert_s_n'],1)
        self.assertEqual(result['alert_s_p50'],0.)

    def test_slow_feeds_need_rate_configuration(self):
        for hz in (1,2):
            old = replay(hz,5)
            self.assertFalse(any(x['integrity'][0].get('displacement',{}).get('time_guarded') for x in old))

    def test_persistence_uses_only_distinct_packets(self):
        for hz in (1,2,5,10):
            with self.subTest(hz=hz):
                frames = replay(hz,hz)
                measurements = [r for f in frames for r in f['integrity'] if 'displacement' in r]
                self.assertEqual(len(measurements),16*hz-3)
                self.assertFalse(any(f['report_health']['A']=='silent' for f in frames))
                alarms = [r['packet_t'] for r in measurements if r['displacement']['time_guarded']]
                self.assertTrue(alarms)
                self.assertGreaterEqual(min(alarms),8.)
                self.assertLess(min(alarms),14.)

    def test_packets_after_outage_need_new_evidence(self):
        rows = replay(1,1,(8,9,10))
        self.assertEqual(rows[261]['report_health']['A'],'silent')
        self.assertIsNone(rows[331]['integrity'][0]['report_id'])
        # A displaced packet outside the acquisition gate must not recover the ID.
        self.assertEqual(rows[420]['integrity'][0]['status'],'outside_gate')
        clean = replay(1,1,(8,9,10),change=20)
        self.assertEqual(clean[420]['integrity'][0]['displacement']['assessment'],'warming_up')
