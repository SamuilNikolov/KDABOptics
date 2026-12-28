import math
import unittest

from .field_scale import METHODS,measure,summarize,trend


class ScaleTests(unittest.TestCase):
    def series(self):
        return [(i,i/10.,4.*(100+i),100+i,100+i if i<50 else None) for i in range(60)]

    def test_calibration_and_matched_growth(self):
        for name in METHODS[:3]:
            data=list(measure(self.series(),name))
            row=summarize(data)
            self.assertEqual((row['calibration'],row['evaluation'],row['unpaired']),(20,30,10))
            self.assertEqual(row['intervals'],20)
            self.assertEqual(row['median_abs_pct'],0.)
            self.assertEqual(row['p95_abs_growth_per_s'],0.)
            self.assertIsNone(data[19][7])
            self.assertIsNone(data[-1][8])
            self.assertEqual(data[30][9],20)

    def test_robust_trend_uses_no_future_samples(self):
        ts=[i/10. for i in range(11)]
        lengths=[math.exp(t) for t in ts]
        lengths[8]=500.
        self.assertAlmostEqual(trend(ts,lengths,9),math.exp(.9))
        lengths[10]=600.
        self.assertAlmostEqual(trend(ts,lengths,9),math.exp(.9))
        ts[9]=2.
        self.assertEqual(trend(ts,lengths,9),lengths[9])
        for name in METHODS[:3]:
            raw=list(measure(self.series(),name))
            refined=list(measure(self.series(),name+'_trend'))
            self.assertEqual(raw[20][6],refined[20][6])

    def test_future_reference_cannot_change_calibration(self):
        data=self.series()
        data[20]=(20,2.,480.,120.,60.)
        output=list(measure(data,'width'))
        self.assertEqual(output[20][6],.25)
        self.assertEqual(output[20][8],100.)
        self.assertAlmostEqual(output[30][-1],-math.log(2.))

    def test_missing_previous_does_not_move_interval(self):
        data=self.series()
        data[20]=(20,2.,480.,120.,None)
        out=list(measure(data,'height'))
        self.assertIsNone(out[30][-1])
        self.assertIsNotNone(out[31][-1])

    def test_bad_data(self):
        for data in ([],self.series()[:4],self.series()[::-1],
                     [(0,0.,0.,100.,1.)]+self.series()[1:]):
            with self.assertRaises(ValueError):
                list(measure(data,'height'))
