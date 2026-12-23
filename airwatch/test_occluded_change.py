from dataclasses import replace
import json
import unittest

import numpy as np

from .gap_evidence import Packet
from .occluded_change import Occlusion


def fixture(lost=2,change=7,jump=(25.,0.,10.)):
    rows = []
    for i in range(15):
        t = i*.2
        point = np.array([0.,1000.+20.*t,0.])
        o = None if 6<=i<6+lost else dict(track=3,ray_enu=[0.,1.,0.],eye_enu=[0.,0.,0.])
        rows.append(Packet(t,t+.02,point+(np.array(jump) if i>=change else 0.),i,o,1 if o else None))
    return rows


def scan(rows):
    engine = Occlusion()
    return [v for p in rows if (v:=engine.push(p)) is not None]


class OcclusionTests(unittest.TestCase):
    def test_both_missing_counts_and_all_possible_times(self):
        for lost in (1,2):
            for onset in range(6,7+lost):
                rows = fixture(lost,onset)
                sole, = scan(rows)
                json.dumps(sole,allow_nan=False)
                self.assertEqual(sole['prior_in_gate'],6)
                self.assertTrue(all(sole['policy'].values()))
                self.assertEqual(sole['report_bracket_s'],[rows[onset-1].stamp,rows[onset].stamp])
                self.assertEqual(sole['optical_bracket_s'],[rows[5].stamp,rows[6+lost].stamp])
                np.testing.assert_allclose(sole['optical_jump_right_up_m'],[25.,10.],atol=1.e-8)

    def test_no_reidentification_across_new_epoch_or_missing_positions(self):
        for edits in (dict(epoch=2),dict(point=None),dict(observation=None)):
            seq = fixture()
            seq[8] = replace(seq[8],**edits)
            self.assertEqual(scan(seq),[])
        self.assertEqual(scan(fixture(0)),[])
        self.assertEqual(scan(fixture(3)),[])
        rows = fixture()
        rows.pop(6)
        self.assertEqual(scan(rows),[])

    def test_transverse_claim_requires_visual_support(self):
        sole, = scan(fixture(jump=(0.,150.,0.)))
        self.assertGreater(sole['report_score'],5.)
        self.assertFalse(any(sole['policy'].values()))
        with self.assertRaises(ValueError):
            scan(fixture()[::-1])
