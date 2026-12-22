"""Check exact reference lags and separate motion proposals from first-stage boxes."""
import unittest

import numpy as np

from .images import Sweep
from .peak_review import MODES,changes,evaluate,probes,summarize


class ProposalTests(unittest.TestCase):
    def test_rank_control_matches_stream(self):
        rng = np.random.default_rng(101)
        frames = list(rng.integers(0,255,(87,90,160),dtype=np.uint8))
        sweep = Sweep('rank')
        for i,image in enumerate(frames):
            output = sweep.update(image,386.9+i/30)
            if i>=36:
                raw,energy = changes(frames[i-36:i+1],6,17)
                np.testing.assert_array_equal(raw,sweep.raw[1])
                np.testing.assert_array_equal(energy,output[1])

    def test_slow_mode_and_restart(self):
        rng = np.random.default_rng(73)
        frames = list(rng.integers(0,255,(65,90,160),dtype=np.uint8))
        slow,short = Sweep('slow'),Sweep('rank')
        for start in (0.,12.8):
            for i,image in enumerate(frames):
                t = start+i/30
                value = slow.update(image,t)
                reference = short.update(image,t)
                if i<6:
                    self.assertIsNone(value)
                    continue
                if i<36:
                    raw,energy = short.raw[1],reference[1]
                else:
                    raw,energy = changes(frames[i-36:i+1],18,36)
                np.testing.assert_array_equal(raw,slow.raw[1])
                np.testing.assert_array_equal(energy,value[1])
                self.assertLessEqual(len(slow.history),38)

    def test_uniform_background(self):
        flat = [np.zeros((90,160),dtype=np.uint8)]*37
        self.assertEqual(list(probes(flat,None)),[(mode,[],[]) for mode in MODES])
        with self.assertRaises(ValueError):
            list(probes(flat[1:],None))

    def test_scoring_after_scan(self):
        groups = [('rank',[(25,0)],[]),('long_rank',[(24,0)],[]),
                  ('long_both',[(24,0)],[np.array([10.,0.])])]
        truth = dict(visible=[True,False],size=np.array([[100.,54.]]),center=np.zeros((1,2)))
        rows = list(evaluate([(0,groups),(1,groups)],truth))
        self.assertEqual(len(rows),3)
        self.assertEqual([(r['near'],r['strong'],r['near_only']) for r in summarize(rows)],
                         [(0,0,0),(1,0,1),(1,1,0)])
        with self.assertRaises(ValueError):
            summarize(rows[:-1])
