from copy import deepcopy
import unittest

from .pass_panels import panels,PRIMARY,CASES,KEY_CASES,DETAIL
from .pass_schedule import block
from .pass_measurements import PROFILES,innovations,on_pass
from .test_analytic_pass import EXAMPLE
from .test_pass_measurements import FixtureRandom


def fixture():
    draws = innovations(FixtureRandom())
    spec = dict(family='maneuver',cell=['medium','crossing','slow'],replicate=0,sign=1)
    scenes = [(k,on_pass(EXAMPLE,draws,noise)) for k,noise in PROFILES.items()]
    return spec,block(spec,dict(geometry=EXAMPLE.station()),scenes,('peak','joint5'))


class PanelTests(unittest.TestCase):
    def test_denominators_and_gains(self):
        s,a = fixture()
        b = deepcopy(a)
        for group in b['profiles'].values():
            for data in group.values():
                data['methods']['joint5']['early'] = True
        blocks = [(s,a),(dict(s,replicate=2),b)]
        main,sub,precision = panels(blocks,('peak','joint5'))
        self.assertEqual(len(main),len(CASES)*2*2*len(PROFILES))
        self.assertEqual(len(sub),3*len(DETAIL)*2*len(KEY_CASES))
        self.assertEqual(len(precision),len(PRIMARY))
        ref = {(r['profile'],r['delay_ms'],r['axis'],r['size']):r for r in main if r['method']=='peak'}
        for r in main:
            self.assertEqual(r['stations'],2)
            if r['method']=='joint5':
                self.assertGreaterEqual(r['early'],1)
                self.assertLessEqual(r['signed'],1)
            expected = 0 if r['axis'] in ('control','radial') else 2
            self.assertEqual(sum(r[k] for k in ('contaminated','silent','direction_failed','late',
                                               'imprecise','prompt_accurate')),expected)
            base = ref[r['profile'],r['delay_ms'],r['axis'],r['size']]
            self.assertEqual(r['signed']-base['signed'],r['signed_gained']-r['signed_lost'])
        for r in precision:
            self.assertEqual(r['stations'],2)
            self.assertEqual(r['candidate_count']-r['reference_count'],r['difference_count'])
            self.assertEqual(r['gained']-r['lost'],r['difference_count'])
            self.assertAlmostEqual(r['alpha'],.05/24.)

    def test_duplicate_station_rejected(self):
        row = (dict(family='circuit',cell=['x','y'],replicate=2),{})
        with self.assertRaises(ValueError):
            panels([row,row],('peak','joint5'))
