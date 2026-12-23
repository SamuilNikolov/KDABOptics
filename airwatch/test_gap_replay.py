import unittest

import numpy as np

from .cadence_campaign import make_feed
from .gap_evidence import aligned,scan
from .gap_replay import apply_loss,score
from .test_step_campaign import label_inputs


class GapReplayTests(unittest.TestCase):
    def test_first_changed_packet_missing(self):
        clip,feed,state,delta = label_inputs()
        state[-1][25] = True
        lost = apply_loss(feed,state[-1])
        records = scan(aligned(clip['optical'],lost,5),5)
        strict = score(clip,state,delta,records[1,1.5])
        self.assertFalse(strict['eligible'])
        self.assertIsNone(strict['alert_s'])
        record = records[1,2.25]
        row = score(clip,state,delta,record)
        self.assertTrue(row['eligible'] and row['aligned'] and row['correct_link'] and row['support'])
        self.assertAlmostEqual(row['bracket_s'],.4)
        self.assertAlmostEqual(row['alert_s'],.8)
        self.assertAlmostEqual(row['vector_error_m'],0.,places=5)
        self.assertAlmostEqual(row['plane_error_m'],0.,places=5)
        clip['targets'][record['found'][0]['frames'][0]] = ['B739']
        self.assertEqual(score(clip,state,delta,record),dict(row,correct_link=False))
        state[-1][25] = False
        with self.assertRaisesRegex(ValueError,'mask'):
            score(clip,state,delta,record)

    def test_control_and_spatial_mask_match_legacy_loss_arm(self):
        n = 80
        t = np.arange(n)/5.
        ray = np.tile([0.,1.,0.],(n,1))
        position = ray*(1000.+35.*t)[:,None]
        state = (t,t,position,position-ray*7.,ray,np.tile([1.,0.,0.],(n,1)),
                 np.zeros_like(position),np.arange(n)%7==0)
        reference,expected = make_feed(state,'loss_side25',-1)
        for case in ('delay','noisy','side25','no_fix'):
            feed,delta = make_feed(state,case,-1)
            masked = apply_loss(feed,state[-1])
            self.assertEqual(masked.stamps,reference.stamps)
            if case=='side25':
                np.testing.assert_array_equal(masked.points['A'],reference.points['A'])
                np.testing.assert_array_equal(delta,expected)
            if case=='no_fix':
                self.assertTrue(any(v is None for v in masked.points['A']))
        with self.assertRaises(ValueError):
            apply_loss(feed,state[-1][:-1])

    def test_post_change_silence_is_no_decision(self):
        clip,feed,state,delta = label_inputs()
        state[-1][25:] = True
        lost = apply_loss(feed,state[-1])
        for record in scan(aligned(clip['optical'],lost,5),5).values():
            row = score(clip,state,delta,record)
            self.assertFalse(row['delivered'] or row['eligible'] or row['aligned'])
            self.assertIsNone(row['vector_error_m'])
            self.assertIsNone(row['alert_s'])
