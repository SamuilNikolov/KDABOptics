import unittest

import numpy as np

from .distance_fixed import METHODS,GAIN,estimates,load,replay,tape,frozen
from .distance_fixed_results import score
from .distance_followup import FIRST,N,design
from .distance_trials import FIRST as PRIOR,N as COUNT
from .split_scan import FIELDS
from .test_distance import example


class FixedTests(unittest.TestCase):
    def test_same_measurement_across_actions(self):
        sample = example()
        x = np.vstack((sample,sample))
        x[1,FIELDS.index('distance')] *= -1.
        actions,gain = estimates(x,load())
        self.assertEqual(gain[0],gain[1])
        for name in METHODS:
            d = actions[name]
            self.assertAlmostEqual(d[0],-d[1])
            self.assertGreaterEqual(d[0],7.)
        self.assertEqual(actions['guard'][0],
                         actions['always' if gain[0]>=GAIN else 'original'][0])
        x[0,FIELDS.index('alignment')] = 0.
        with self.assertRaises(ValueError):
            estimates(x,load())

    def test_stop_and_sign_are_paired(self):
        row = np.column_stack((np.array([[1.,0.,1.,0.,0.]]),example()))
        empty = row[:0]
        detector = frozen()
        detector['cut']['blend'][1] = 0.
        rows = [empty,row,row,row,empty,row]
        bank = score(rows,np.array([60.,60.]),load(),detector)
        for m,v in bank.items():
            for k in ('response','false','eligible','wrong','paired'):
                np.testing.assert_array_equal(v[k],bank['original'][k])
            np.testing.assert_array_equal(v['gained']-v['lost'],
                                          v['within5']-bank['original']['within5'])
        self.assertEqual(bank['original']['false'].tolist(),[False,True])
        self.assertEqual(bank['original']['wrong'].tolist(),[1,1])

    def test_silent_block(self):
        empty = np.empty((0,len(FIELDS)+5))
        bank = score([empty]*3,np.array([12.]),load(),frozen())
        self.assertTrue(all(v['response'][0]==0 for v in bank.values()))

    def test_no_seed_reuse(self):
        self.assertGreaterEqual(FIRST,PRIOR+COUNT)
        for start in range(FIRST,FIRST+N,24):
            a = [design(i,'example') for i in range(start,start+24)]
            self.assertEqual([x[0] for x in a],['state']*12+['receipt']*12)
            self.assertEqual(sum(x[2]==0. for x in a),8)
            self.assertTrue(all(5.<=x[1]<90. for x in a))

    def test_stream_uses_same_epoch(self):
        data = list(tape('diamond','cancellation'))
        raw = replay(data,'DEMO',load(),'original')
        opt = replay(data,'DEMO',load(),'guard')
        self.assertEqual(raw['decision_s'],opt['decision_s'])
        self.assertEqual(raw['along_m'],opt['unadjusted_m'])
        self.assertIsNone(replay([e for e in data if e['kind']!='frame'],'DEMO',load()))
        self.assertEqual(opt,replay([e for e in data if e['arrival_s']<=opt['emitted_s']],'DEMO',load()))
