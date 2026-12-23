import json
import unittest

import numpy as np

from sitegeo import llh
from .arrival import ArrivalQueue
from .delivery_replay import arrivals
from .gap_evidence import aligned,scan
from .step_stream import stream
from .test_step_replay import setup


def replay(frames,feed,hold=.25,budget=2.25):
    reports = []
    for t,p in zip(feed.stamps['A'],feed.points['A'],strict=True):
        row = dict(id='A',t=t,position_valid=p is not None)
        if p is not None:
            row['lon'],row['lat'],row['h'] = llh(p).tolist()
        reports.append(row)
    events = arrivals(frames,reports,'prompt',839)
    q = ArrivalQueue(hold)
    out = list(stream(events,q,'A',budget=budget))
    json.dumps(out,allow_nan=False)
    actual = [r['t'] for f in out for r in f['reports']]
    if actual!=feed.stamps['A']:
        raise AssertionError('changed target inventory')
    peaks = [(f,r['peak']) for f in out for r in f['reports'] if 'peak' in r]
    return out,peaks


class StepStreamTests(unittest.TestCase):
    def test_agreement_with_frozen_detector(self):
        for missing in ((),(150,),(162,)):
            frames,feed = setup([25.,0.,-10.],missing)
            match, = scan(aligned(frames,feed,5),5)[2,2.25]['found']
            out,peaks = replay(frames,feed)
            (f,e), = peaks
            self.assertTrue(e['guarded'] and e['adjusted'] and e['transverse_support'])
            self.assertTrue(e['screened_transverse']['supported'])
            self.assertAlmostEqual(e['first_after_s'],match['onset_s'])
            self.assertAlmostEqual(e['last_before_s'],match['last_before_s'])
            self.assertAlmostEqual(e['raw_score'],match['score'],places=6)
            self.assertTrue(.25-1.e-7<=f['decision_s']-match['decision_s']<=.26+1.e-7)
            np.testing.assert_allclose([e[k+'_m'] for k in ('east','north','up')],match['enu_m'],atol=1.e-6)

    def test_radial_needs_separate_optical_check(self):
        frames,feed = setup([0.,150.,0.])
        out,peaks = replay(frames,feed)
        (_,e), = peaks
        self.assertTrue(e['guarded'])
        self.assertFalse(e['transverse_support'])
        self.assertFalse(e['screened_transverse']['supported'])
        self.assertAlmostEqual(e['optical']['report_along_ray_m'],150.,places=5)
        self.assertFalse(any(r['bearing']['time_guarded'] for f in out for r in f['reports'] if 'bearing' in r))

    def test_lost_evidence(self):
        frames,feed = setup([25.,0.,0.])
        frames[150]['observations'] = []
        _,peaks = replay(frames,feed)
        (_,e), = peaks
        self.assertTrue(e['adjusted'])
        self.assertFalse(e['transverse_support'])
        self.assertEqual(e['optical']['status'],'missing_optics')

    def test_invalid_reset_and_epoch(self):
        frames,feed = setup([25.,0.,0.])
        feed.points['A'][25] = None
        out,peaks = replay(frames,feed)
        self.assertFalse(peaks)
        self.assertEqual(out[150]['health'],'position_unavailable')
        frames,feed = setup([25.,0.,0.])
        for f in frames[150:]:
            f['epoch'] = 2
        _,peaks = replay(frames,feed)
        self.assertFalse(peaks)

    def test_gap_budget_and_no_exposure(self):
        frames,feed = setup([25.,0.,0.],(150,))
        out,peaks = replay(frames[:-20],feed,budget=1.5)
        self.assertFalse(peaks)
        self.assertEqual(out[-1]['health'],'no_exposure')
        self.assertIn('excess_gap',[r['eligibility'] for f in out for r in f['reports']])
