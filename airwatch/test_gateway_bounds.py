from dataclasses import replace
from pathlib import Path
import unittest

from .freshness_trials import draw
from .gateway_bounds import Observation,bounds
from .gateway_bound_trials import target
from .peer_trials import packets
from .test_gateway_fit import samples,panel,opinion


def target_samples(seconds,distance):
    rows = samples('target',40.,seconds=seconds,distance=distance)
    return [Observation(r,('track',1),-40.*seconds-distance if r.snapshot>=6. else 0.,40.)
            for r in rows]


class TestGatewayBounds(unittest.TestCase):
    def test_partial_delay(self):
        peer = opinion(panel(seconds=.5))
        for fraction in (0.,.25,.5,.75,1.):
            rows = target_samples(.5*fraction,0.)
            result = bounds(rows,peer,10.)
            self.assertEqual(result.direction,0)
            self.assertFalse(result.image_agrees)
            self.assertLessEqual(result.low,0.)
            self.assertGreaterEqual(result.high,0.)
            self.assertAlmostEqual(result.estimate,10.-20.*fraction)

    def test_both_endpoints(self):
        for lag in (-.4,.4):
            peer = opinion(panel(seconds=lag))
            for shift in (-50.,50.):
                rows = target_samples(lag,-shift)
                shared = bounds(rows,peer,10.,'shared')
                independent = bounds(rows,peer,10.,'independent')
                union = bounds(rows,peer,10.)
                self.assertAlmostEqual(shared.estimate,shift)
                self.assertAlmostEqual(independent.estimate,shift-40.*lag)
                self.assertTrue(union.image_agrees)
                self.assertEqual(union.low,min(independent.low,shared.low))
                self.assertEqual(union.high,max(independent.high,shared.high))
                self.assertGreater(union.direction*shift,0.)

    def test_bracket_and_links(self):
        peer = opinion(panel(seconds=.4))
        rows = target_samples(.4,-50.)
        self.assertIsNone(bounds(rows,peer,9.))
        self.assertIsNone(bounds(rows,replace(peer,after=.1),10.))
        self.assertIsNone(bounds(rows,replace(peer,kind='distance'),10.))
        self.assertTrue(bounds(rows,peer,10.).image_agrees)
        rows[6] = replace(rows[6],link=None)
        self.assertFalse(bounds(rows,peer,10.).image_agrees)
        rows[6] = replace(rows[6],link=('track',1))
        result = bounds(rows,peer,10.)
        rows[-1] = replace(rows[-1],offset_m=-1000.)
        self.assertEqual(bounds(rows,peer,10.),result)
        multi = bounds(rows,replace(peer,through=7.),10.)
        self.assertGreater(multi.comparisons,result.comparisons)
        self.assertGreaterEqual(multi.high,result.high)
        self.assertLessEqual(multi.low,result.low)

    def test_missing_direction_is_not_a_vote(self):
        name = 'cross_40_750'
        scene = draw(name,50,Path('.'),None)
        raw = packets(scene,name,50,'shared')
        null = list(target(scene,name,raw,None,0.))
        self.assertEqual(len(null),24)
        self.assertTrue(all(not r['clock'] and not r['signed'] and not r['evaluated'] for r in null))

    def test_time_and_location_interventions_are_orthogonal(self):
        name = 'cross_40_750'
        scene = draw(name,70,Path('.'),None)
        common = packets(scene,name,70,'shared')
        zero = packets(scene,name,70,'shared',fraction=0.)
        independent = packets(scene,name,70,'fresh')
        self.assertEqual(zero[:2],independent[:2])
        later = packets(scene,name,70,'shared',shift_offset=2.)
        self.assertEqual([f for f,_ in common[1].values()],[f for f,_ in later[1].values()])
        self.assertTrue(any(states!=later[1][i][1] for i,(_,states) in common[1].items()))
        with self.assertRaises(ValueError):
            packets(scene,name,70,'shared',fraction=-1.)
