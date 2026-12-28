import unittest

from .size_transfer import evaluate,zoom


class TransferTests(unittest.TestCase):
    def test_release(self):
        from .check_size_transfer import check
        self.assertEqual(check(),152)

    def series(self):
        return [(i,0,i/10.,'supported',1000.,90.,1. if i<20 else 1.25,40.,20.) for i in range(41)]

    def test_inverse_scale_and_freeze(self):
        rows=self.series()
        status,original=evaluate(rows,'recorded','width')
        self.assertEqual(status,('ok',41,20,21))
        self.assertEqual(original[-1][6:8],(1000.,0.))
        _,changed=evaluate(rows,'scaled','width')
        self.assertEqual(changed[-1][6],800.)
        self.assertAlmostEqual(changed[-1][7],-20.)
        self.assertEqual(changed[-1][5],original[-1][5])
        self.assertEqual(zoom(0.),1.)

    def test_support_and_short_recording(self):
        rows=self.series()
        self.assertEqual(evaluate([],'recorded','width')[0][0],'no_pair')
        self.assertEqual(evaluate(rows[:4],'recorded','width')[0][0],'sparse')
        self.assertEqual(evaluate(rows[:15],'recorded','width')[0][0],'short')

    def test_no_future_scale_or_range_data(self):
        rows=self.series()
        first=evaluate(rows[:33],'scaled','geometric_trend')[1]
        full=evaluate(rows,'scaled','geometric_trend')[1]
        self.assertEqual(first,full[:33])
        self.assertIsNone(first[0][6])
        self.assertIsNotNone(first[-1][-1])
