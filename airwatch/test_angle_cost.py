import unittest

from . import angle_sensitivity as study
from .angle_cost import panels
from .check_angle_cost import paired
from .check_pass import counts,quantitative


class AngleCostTests(unittest.TestCase):
    def test_first_time_comparisons(self):
        s = next(study.tasks())
        result = study.station(study.Fleet(),s,study.design())
        keys = {}
        for r in panels([(s,result)]):
            key = r['profile'],r['delay_ms'],r['axis'],r['size']
            if r['method']=='joint5':
                keys[key] = r
            ref = keys[key]
            counts(r,1)
            quantitative(r)
            paired(ref,r,1)
        self.assertEqual(len(keys),656)
        with self.assertRaises(ValueError):
            paired(ref,dict(r,raw_gained=1),1)
        with self.assertRaises(ValueError):
            paired(ref,dict(r,lost_by_2s=2),1)
