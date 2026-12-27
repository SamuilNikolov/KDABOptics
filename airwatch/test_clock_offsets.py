import unittest
import numpy as np

from . import clock_offsets as study


class OffsetTests(unittest.TestCase):
    def test_drop_window(self):
        stamps = np.arange(10,dtype=float)
        selected = {i:(float(i),i+.1) for i in range(10)}
        truth = {i:i for i in selected}
        a = study.witness(80,dict(pulse=stamps),selected,truth,4.,.5)
        for i,key in selected.items():
            if 3<=i<6:
                self.assertTrue(np.isnan(a['gap'][key]))
            else:
                self.assertEqual(a['gap'][key],a['complete'][key])

    def test_balanced(self):
        rows = dict(study.trial(study.FIRST_SEED,.1,lambda:False))
        self.assertEqual(len(rows),24)
        for key,row in rows.items():
            self.assertEqual(row.shape,(3,5))
            self.assertTrue(np.all(row[:,4]<=row[:,3]))
            self.assertEqual(key[2],0. if key[1]=='none' else .5)
        with self.assertRaises(InterruptedError):
            next(study.trial(study.FIRST_SEED,.1,lambda:True))
