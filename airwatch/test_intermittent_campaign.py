import unittest

from .intermittent_campaign import validate
from .intermittent_report import summary
from .intermittent_trial import CASES, endpoint, target
from .test_rate_stream import inputs


def trial(profile='bursty', hold=250):
    spec = dict(clip='WX_Clear_landing_DA42', profile=profile, hold_ms=hold, seed=1)
    rows = []
    for c in CASES:
        h = target(c,1)
        for g in range(3):
            row = dict(case=c, gaps=g, sigma=3., duration=6., expected_m=h, released=76,
                       decision_s=15.68+hold/1000., status='warming_up', link='unavailable',
                       fit=dict(status='unavailable'), samples=12)
            if g:
                row.update(status='ready', link='verified', samples=29,
                           fit=dict(status='estimated', estimate_m=h, base_m=4., noise_m=3.,
                                    clock_m=1., sensitivity=.05, critical_m=max(0.,abs(h)-4.)/.05,
                                    max_weight=.1, mean_time_s=11.6))
            rows.append(row)
    return spec,rows


class CampaignTests(unittest.TestCase):
    def test_delivery_and_allowance_have_separate_effects(self):
        data = [trial(),trial('slow',800)]
        for s,rows in data:
            validate(s,rows)
        groups = {(r['profile'],r['gaps'],r['cap_m']):r for r in summary(data)
                  if r['scope']=='all' and r['case']=='up_drift'}
        self.assertEqual(groups['bursty',0,50]['paired'],0)
        self.assertEqual(groups['bursty',1,50]['timely_paired'],1)
        self.assertEqual(groups['slow',2,50]['timely_paired'],0)
        self.assertEqual(groups['slow',2,50]['recovered'],1)
        self.assertEqual(groups['slow',2,50]['paired'],1)
        self.assertEqual(groups['slow',2,200]['paired'],0)

    def test_fixed_endpoint_no_substitution(self):
        events = inputs()
        end = [e for e in events if e['kind']=='report'][36]
        data = [e for e in events if e is not end]
        # A final tick ensures an actual decision clock for every released frame.
        data.append(dict(kind='tick',arrival_s=12.))
        rows, estimates, counts = endpoint(data,250,end['data']['t'])
        self.assertEqual(counts['reports_released'],49)
        self.assertTrue(all(r['status']=='absent' for r in rows))
        self.assertNotIn(end['data']['t'],estimates)

    def test_changed_paired_support_fails(self):
        spec,rows = trial()
        rows[2]['link'] = 'unknown'
        with self.assertRaises(ValueError):
            validate(spec,rows)
        spec,rows = trial()
        rows[-1]['released'] = 75
        with self.assertRaises(ValueError):
            validate(spec,rows)
