"""Regressions for common-support paint and confidence comparisons."""
import unittest

from .contour_sensitivity import COATS,MODELS,compare,matched_response
from .sweep_sensitivity import persistence


def fixture():
    return {a:{c:[dict(frame=i,tick=i*3,track=1,rechecked=False,projected_px=120+i,
                      outcome='correct',twin_gap=.5) for i in range(4)] for c in COATS} for a in MODELS}


class SensitivityTests(unittest.TestCase):
    def test_different_search_shared_direct_support(self):
        data = fixture()
        data['Edge']['stock'][0].update(track=2,rechecked=True)
        data['Edge']['blue'][1].update(track=None,twin_gap=None,outcome='missed')
        data['Control']['repeat'][2]['rechecked'] = True
        with self.assertRaises(ValueError):
            list(matched_response(data,MODELS,MODELS[1:]))
        data['Contour']['repeat'][2]['rechecked'] = True
        for row in matched_response(data,MODELS,MODELS[1:]):
            self.assertEqual((row['common_n'],row['direct_n']),(3,1))

    def test_leader_runs(self):
        obs = [dict(frame=i,tick=i/30,track=2,candidate='DA42',prediction='',twin_gap=.05)
               for i in range(101)]
        obs[90]['prediction'] = 'DA42'
        obs[91].update(candidate='DA62',twin_gap=-.03)
        obs[92].update(track=3)
        obs[93].update(track=None,candidate=None,twin_gap=None)
        obs[94].update(candidate=None,twin_gap=None)
        r = persistence('DA42',obs)
        self.assertEqual((r['right_longest'],r['right_published'],r['right_withheld_90plus']),(91,1,1))
        self.assertEqual((r['switches'],r['missed'],r['no_candidate'],r['wrong_longest']),(1,1,1,1))
        self.assertEqual((r['right'],r['wrong']),(98,1))
        obs[99]['frame'] = 98
        with self.assertRaises(ValueError):
            persistence('DA42',obs)

    def test_distinct_denominators(self):
        data = fixture()
        data['Contour']['white'][0].update(twin_gap=None,outcome='abstained')
        data['Control']['repeat'][1].update(outcome='abstained')
        for g in data.values():
            g['red'][2].update(rechecked=True)
        data['Control']['blue'][3].update(twin_gap=-.25,outcome='abstained')
        results = list(compare(data))
        self.assertEqual(len(results),9)
        for r in results:
            self.assertEqual((r['common_n'],r['direct_n'],r['both_controls_all_models']),(3,2,3))
            flips = int((r['arm'],r['coat'])==('Control','blue'))
            self.assertEqual(r['direct_reversed'],flips)
            self.assertEqual(r['wrong'],0)
            self.assertEqual(r['abstained'],flips+int((r['arm'],r['coat'])==('Contour','white')))

    def test_midpoint_and_repeat(self):
        data = fixture()
        for row in data['Edge']['repeat']:
            row['twin_gap'] = .25
        for row in data['Edge']['white']:
            row['twin_gap'] = .125
        r = next(compare(data))
        self.assertEqual((r['common_shift50'],r['common_repeat_abs50'],r['direct_abs95']),(-.25,.25,.25))

    def test_empty_support(self):
        data = fixture()
        for row in data['Edge']['stock']:
            row.update(outcome='abstained',twin_gap=None)
        for r in compare(data):
            self.assertEqual((r['common_n'],r['direct_n'],r['correct']),(0,0,0))
            self.assertIsNone(r['common_shift50'])

    def test_mismatched_trials(self):
        for key,x in [('angle_deg',.01),('track',2),('tick',2),('projected_px',125),
                      ('twin_gap',float('nan')),('outcome','other')]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                data = fixture()
                data['Control']['blue'][0][key] = x
                list(compare(data))
        data = fixture()
        data['Edge']['red'].pop()
        with self.assertRaises(ValueError):
            list(compare(data))
