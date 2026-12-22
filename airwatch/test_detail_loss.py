import unittest

import numpy as np

from .detail_loss import CASES,results,sensor,timing


class DetailLossTests(unittest.TestCase):
    def test_original_and_low_pass_filters(self):
        image = np.zeros((1080,1920,3),'u1')
        image[:,::2] = 240
        self.assertIs(sensor(image,'original'),image)
        for case in CASES[1:]:
            processed = sensor(image,case)
            self.assertEqual(processed.shape,image.shape)
            self.assertEqual(processed.dtype,image.dtype)
            self.assertLess(processed.std(),image.std())
            self.assertAlmostEqual(float(processed.mean()),120.,delta=1.)
        self.assertEqual(int(image.max()),240)
        with self.assertRaises(ValueError):
            sensor(image[:720],'area960')
        with self.assertRaises(ValueError):
            sensor(image,'invalid')

    def test_paired_support_and_transitions(self):
        a = [('correct',.1),('miss',np.nan),('abstain',.2)]
        b = [('wrong',.5),('correct',.2),('miss',np.nan)]
        group = {k:(a if i==0 else b) for i,k in enumerate(CASES)}
        pool = {('DA62','landing','blue','target'):group}
        rows = list(results(pool))
        self.assertEqual(rows[0]['paired'],1)
        self.assertEqual(rows[0]['paired_deg95'],.1)
        self.assertEqual(rows[1]['paired_deg95'],.5)
        self.assertEqual([rows[1][k] for k in ('lost','gained','new_wrong')],[1,1,1])
        group.pop(CASES[1])
        with self.assertRaises(ValueError):
            list(results(pool))

    def test_compute_clock_excludes_filter(self):
        data = [dict(compute_ms=20,filter_ms=50),dict(compute_ms=40,filter_ms=0)]
        self.assertEqual(timing(data),dict(ms50=30.,ms95=39.,filter_ms50=25.,over_budget=1))
        data[1]['filter_ms'] = float('nan')
        with self.assertRaises(ValueError):
            timing(data)
