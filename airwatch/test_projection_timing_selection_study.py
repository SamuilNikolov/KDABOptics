"""Exercise selection and contrast formation on small disjoint windows."""
import unittest

import numpy as np

from .projection_timing_selection_study import CONDITIONS, count, summarize


class SelectionReplay(unittest.TestCase):
    def test_distinct_eligibility(self):
        c = np.ones((4,3,1,6),'u1')
        m = np.full_like(c,15)
        m[0,:,0,0] = 7                 # Different membership across timing rules.
        m[3,:,0,1] = 8
        c[3,:,0,1] = 0                 # No decision, even with one comparison.
        c[:,1,0,2:] = 2
        c[0,0,0,2] = 2
        c[1,0,0,3] = 2
        c[3,0,0,4] = 2
        c[2,1,0,5] = 1
        stats = count(m,c)
        for tag, values in [('raw',[4,4,3,4,4,1]), ('new',[4,3,3,3,3,0]), ('quiet',[1,1,0,1,1,1])]:
            self.assertEqual([stats['along',tag,key][0] for key in ('matched',*CONDITIONS,'difference')], values)

    def test_changing_membership_fails_closed(self):
        code = np.ones((4,3,1,1),'u1')
        mask = np.full_like(code,15)
        mask[0,1,0,0] = 14
        with self.assertRaises(ValueError):
            count(mask,code)

    def test_pair_before_averaging(self):
        code = np.ones((4,3,65,4),'u1')
        mask = np.full_like(code,15)
        code[:,2] = 2
        code[0,1,:,0] = 2
        code[0,0,1::2,1:3] = 2
        groups = [count(mask,code) for _ in range(9)]
        table = {(r['axis'],r['scope'],r['measure']):r for r in summarize(groups)}
        r = table['along','quiet_minus_new','pooled_pp']
        self.assertEqual((r['original'],r['average'],r['tied'],r['higher']), (0.,12.5,32,32))
        self.assertEqual(table['right','raw','pooled_pp']['tied'],64)
