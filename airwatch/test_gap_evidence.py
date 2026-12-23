from dataclasses import replace
import unittest

import numpy as np

from .gap_evidence import Packet,GapScan,aligned,limits,scan
from .step_replay import events
from .test_step_replay import setup


class GapTests(unittest.TestCase):
    def test_strict_is_the_same_scan(self):
        for missing in ((),(120,),(6,12,18,72,210,222),(150,),(162,)):
            frames,feed = setup([25.,0.,-10.],missing)
            seen = {}
            old,_ = events(frames,feed,5,opportunities=seen)
            new = scan(aligned(frames,feed,5),5)
            for order in (1,2):
                strict = new[order,1.5]
                self.assertEqual(seen[order],strict['opportunities'])
                self.assertEqual(len(strict['found']),len(old[order]))
                for a,b in zip(strict['found'],old[order],strict=True):
                    for k in ('score','time_guarded','onset_s','decision_s','enu_m','transverse_supported'):
                        self.assertEqual(a[k],b[k])

    def test_missing_first_packet_produces_bracket(self):
        frames,feed = setup([25.,0.,-10.],missing=(150,))
        result = scan(aligned(frames,feed,5),5)
        for order in (1,2):
            self.assertFalse(result[order,1.5]['found'])
            event, = result[order,2.25]['found']
            self.assertAlmostEqual(event['last_before_s'],4.8)
            self.assertAlmostEqual(event['onset_s'],5.2)
            self.assertAlmostEqual(event['bracket_s'],.4)
            self.assertAlmostEqual(event['decision_s'],5.8)
            self.assertTrue(event['transverse_supported'])
            np.testing.assert_allclose(event['enu_m'],[25.,0.,-10.],atol=1.e-6)

    def test_lost_confirmation_packet_also_counts_as_gap(self):
        frames,feed = setup([25.,0.,0.],missing=(168,174))
        out = scan(aligned(frames,feed,5),5)
        for order in (1,2):
            self.assertNotIn(5.,out[order,2.25]['opportunities'])
            e, = out[order,3.25]['found']
            self.assertAlmostEqual(e['decision_s'],6.)
            self.assertAlmostEqual(e['scan_gap_s'],.6)
            self.assertAlmostEqual(e['fit_gap_s'],.2)

    def test_explicit_invalid_position_or_long_silence_resets_all(self):
        frames,feed = setup([25.,0.,0.])
        data = list(aligned(frames,feed,5))
        data[25] = Packet(5.,5.,None)
        for packets in (data,data[:23]+data[26:]):
            out = scan(packets,5)
            self.assertFalse(any(r['found'] for r in out.values()))

    def test_old_track_number_with_new_epoch_never_confirms(self):
        frames,feed = setup([25.,0.,0.])
        data = [replace(p,epoch=2) if p.stamp>=5. else p for p in aligned(frames,feed,5)]
        for r in scan(data,5).values():
            e, = r['found']
            self.assertEqual(e['visual']['status'],'broken_link')
            self.assertFalse(e['transverse_supported'])
            self.assertTrue(e['time_guarded'])

    def test_nominal_1hz_long_gap_is_report_only(self):
        data = []
        for i in range(18):
            if i==8:
                continue
            o = dict(track=1,eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.])
            data.append(Packet(i,i+.01,[25. if i>=8 else 0.,900.+i*5.,0.],i,o,1))
        self.assertEqual(limits(1),(1.5,2.25))
        for order in (1,2):
            e, = scan(data,1)[order,2.25]['found']
            self.assertEqual(e['visual']['status'],'broken_link')
            self.assertEqual(e['bracket_s'],2.)
            self.assertFalse(e['transverse_supported'])

    def test_invalid_inputs_leave_history_untouched(self):
        engine = GapScan(5)
        engine.push(Packet(2.,2.1,[1,2,3]))
        for p in [Packet(1.,2.1,None),Packet(3.,2.2,None),Packet(3.,3.,[1,np.nan,3]),
                  Packet(3.,3.,[1,2,3],observation={}),Packet(2.05,2.05,None)]:
            with self.assertRaises(ValueError):
                engine.push(p)
        self.assertEqual(engine.last,2.)
        self.assertEqual(len(engine.model.history),1)
        with self.assertRaises(ValueError):
            GapScan(4)
