import unittest
import numpy as np

from .traffic_head import replacement


class ReplacementTests(unittest.TestCase):
    def test_polarity_control(self):
        from .traffic_head import verify_control
        recipe = dict(baseline='Balanced811',fraction=.25)
        index = [dict(row=i,frame=i+1,clip='train',model='DA42') for i in range(2)]
        control = dict(recipe=recipe,replacements=index)
        verify_control(control,recipe,index)
        with self.assertRaises(ValueError):
            verify_control(control,dict(recipe,fraction=.5),index)
        with self.assertRaises(ValueError):
            verify_control(control,recipe,index[::-1])

    def test_polarity_queue(self):
        from .traffic_campaign import stages
        original = list(stages(811,'Mix811',.25))
        paired = list(stages(811,'Pol811',.25,True))
        self.assertEqual(paired[1][-2:],['--polarity-control','TrafficMix811'])
        self.assertEqual(paired[2][:6],['material_cadence','HDPol811','--edge','1920','--phases','departure'])
        self.assertEqual(paired[2][6:],paired[3][2:])
        self.assertEqual(paired[-1][2:4],['TrafficReplayMix811','TrafficReplayPol811'])
        self.assertEqual(original[-1][2:4],['MovingSix811','TrafficReplayMix811'])
        self.assertEqual(len(original),5)
        self.assertFalse(any('Reserve' in v for stage in paired for v in stage))

    def test_preserves_class_order_and_count(self):
        primary = np.repeat(np.arange(5),24)
        extra = np.repeat(np.arange(3),10)
        dst,src = replacement(primary,extra,.25,811)
        self.assertEqual(len(dst),18)
        self.assertEqual(len(set(dst)),18)
        self.assertEqual(len(set(src)),18)
        np.testing.assert_array_equal(primary[dst],extra[src])
        np.testing.assert_array_equal(np.bincount(primary[dst]),[6,6,6])
        np.testing.assert_array_equal((dst,src),replacement(primary,extra,.25,811))

    def test_reject_unbalanced_or_excessive_requests(self):
        primary = np.repeat(np.arange(5),24)
        extra = np.repeat(np.arange(3),10)
        for rate in [0,.5,.6]:
            with self.assertRaises(ValueError):
                replacement(primary,extra,rate,811)
        with self.assertRaises(ValueError):
            replacement(primary,extra[extra!=1],.25,811)
