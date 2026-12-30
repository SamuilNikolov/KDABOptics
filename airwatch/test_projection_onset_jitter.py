"""Independent enumeration of complete consistent paths on small choice sets."""
from itertools import product
import unittest

import numpy as np

from .projection_onset_jitter import CASES, DIGITS, HORIZONS, OFFSETS, choices, paths
from .test_projection_wait import load


def example(counts):
    sizes = np.array(counts)
    valid = np.stack([(DIGITS < sizes[i:i+4]).all(-1) for i in range(9)])[:, None]
    masks = np.tile((valid*15).astype('u1')[:, None], (1, len(CASES), 1, 1))
    calls = (masks != 0).astype('u1')
    return valid, calls, masks


def direct(counts, codes, masks):
    first = np.zeros((len(CASES), 1, 8), bool)
    fail = np.zeros((len(CASES), 1, 2), bool)
    for x in product(*(range(n) for n in counts)):
        rank = [sum(x[i+k]*3**(3-k) for k in range(4)) for i in range(9)]
        for j in range(len(CASES)):
            when = None
            if codes[0, j, 0, rank[0]] == 1:
                for t in range(1, 9):
                    key = t, j, 0, rank[t]
                    ctrl = t, 0, 0, rank[t]
                    if j and codes[ctrl] == 2:
                        break
                    if codes[key] == 2:
                        if masks[key] == masks[ctrl]:
                            when = t
                            first[j, 0, t-1] = True
                        break
            for k, h in enumerate(HORIZONS):
                if when is None or when > h:
                    fail[j, 0, k] = True
    return first, fail


class OnsetJitter(unittest.TestCase):
    def test_overlap(self):
        # Alarm at t=1 if the fourth report uses the first exposure, at t=2
        # if it uses the second. A consistent history can never avoid both.
        valid, codes, masks = example([1]*3+[2]+[1]*8)
        codes[1, 1, 0, 0] = 2
        codes[2, 1, 0, 9] = 2
        first, fail = paths(valid, codes, masks)
        self.assertEqual(first[1, 0].tolist(), [True, True]+[False]*6)
        self.assertFalse(fail[1].any())
        # A simultaneous first control warning disqualifies one of the two.
        codes[1, 0, 0, 0] = 2
        codes[3, 1, 0, 0] = 2
        first, fail = paths(valid, codes, masks)
        self.assertEqual(first[1, 0].tolist(), [False, True]+[False]*6)
        self.assertTrue(fail[1].all())

    def test_exhaustive(self):
        rng = np.random.default_rng(4137)
        for _ in range(16):
            counts = rng.permutation([1]*6+[2]*4+[3]*2)
            valid, codes, masks = example(counts)
            masks[1:] *= rng.integers(0, 2, size=masks[1:].shape, dtype='u1')
            masks[1:][(masks[1:] == 15) & (rng.random(masks[1:].shape) < .3)] = 9
            codes[masks == 0] = 0
            codes[(masks != 0) & (rng.random(codes.shape) < .2)] = 2
            codes[0] = codes[0, :1]
            for a, b in zip(paths(valid, codes, masks), direct(counts, codes, masks)):
                np.testing.assert_equal(a, b)

    def test_public(self):
        def key(x):
            return tuple(x[k] for k in ('profile', 'clock', 'shape', 'axis', 'shift_m', 'deadline_s'))
        base = {key(v): v for v in load('onset_interval') if v['start_ms'] == '-25'}
        rows = load('onset_jitter')
        table = {key(r): r for r in rows}
        self.assertEqual(len(rows), 40)
        self.assertEqual(len(table), 40)
        self.assertEqual(set(base), set(table))
        for k, r in table.items():
            ref = base[k]
            def n(x):
                return int(r[x])
            self.assertEqual(n('scheduled'), 5280)
            for x, y in [('common_all', 'event_all'), ('common_any', 'event_any'), ('common_moved', 'moved')]:
                self.assertEqual(r[x], ref[y])
            self.assertEqual(n('common_all')-n('varying_all'), n('lost'))
            self.assertEqual(n('varying_any')-n('common_any'), n('gained'))
            self.assertLessEqual(n('newly_moved'), n('added_time'))
            self.assertLessEqual(n('varying_moved'), n('varying_all'))
            self.assertLessEqual(n('varying_any'), n('scheduled'))
            self.assertGreaterEqual(n('added_time'), n('gained'))
            self.assertLessEqual(n('varying_all'), int(table[*k[:-1], '8']['varying_all']))
            self.assertLessEqual(n('varying_any'), int(table[*k[:-1], '8']['varying_any']))
        self.assertEqual(table['guarded', 'shared', 'step', 'along', '25', '4']['varying_all'], '228')
        self.assertEqual(table['guarded', 'shared', 'step', 'right', '25', '4']['varying_all'], '3361')

    def test_missing_is_a_choice(self):
        slots = np.zeros((len(OFFSETS), 1, 12), dtype=int)
        slots[0, 0, 0] = -1
        slots[1, 0, 0] = 7
        levels, rank = choices(slots)
        self.assertEqual(levels[0, 0].tolist(), [-1, 0, 7])
        self.assertEqual(levels[0, 1].tolist(), [0, -2, -2])
        self.assertEqual(rank[1, 0, 0], 2)
        slots[2, 0, 0] = 2
        with self.assertRaises(ValueError):
            choices(slots)
