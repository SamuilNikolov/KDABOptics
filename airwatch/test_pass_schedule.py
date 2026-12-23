import unittest
from dataclasses import asdict
from unittest.mock import patch

import numpy as np

from flight import Fleet
from .pass_measurements import PROFILES
from .pass_schedule import tasks,station,prepare,stream_seed,block,validate
from .test_analytic_pass import EXAMPLE
from .test_pass_measurements import FixtureRandom


class ScheduleTests(unittest.TestCase):
    def test_no_measurements_in_task_enumeration(self):
        with patch('airwatch.pass_schedule.np.random.default_rng',side_effect=AssertionError):
            roster = list(tasks())
        self.assertEqual(len(roster),680)
        self.assertEqual(len({station(s) for s in roster}),680)
        for family,n in [('circuit',320),('maneuver',360)]:
            rows = [s for s in roster if s['family']==family]
            self.assertEqual(len(rows),n)
            self.assertEqual(sum(s['sign'] for s in rows),0)
        ids = {stream_seed(name,'unit-test',s) for s in roster for name in ('sensors','geometry')}
        self.assertEqual(len(ids),1360)

    def test_prior_development_station(self):
        spec = next(tasks())
        methods = ('peak','joint5')
        meta,scenes = prepare(Fleet(),spec,'unit-test','development')
        result = block(spec,meta,scenes,methods)
        validate(spec,result,methods)
        self.assertIsNone(result['path'])
        result['profiles']['nominal']['0']['methods']['peak']['early'] = (
            not result['profiles']['nominal']['200']['methods']['peak']['early'])
        with self.assertRaises(ValueError):
            validate(spec,result,methods)

    def test_paired_path_fixture(self):
        spec = dict(family='maneuver',cell=['medium','crossing','fast'],replicate=0,sign=1)
        with patch('airwatch.pass_schedule.np.random.default_rng',return_value=FixtureRandom()):
            meta,scenes = prepare(None,spec,'fixture','development')
        cases = list(scenes)
        self.assertEqual(len(cases),len(PROFILES))
        for _,s in cases:
            np.testing.assert_array_equal(s.t,cases[0][1].t)
            np.testing.assert_array_equal(s.points,cases[0][1].points)
        methods = ('peak','joint5')
        result = block(spec,meta,cases,methods)
        validate(spec,result,methods)
        with self.assertRaises(ValueError):
            validate(spec,dict(result,path=asdict(EXAMPLE)),methods)
