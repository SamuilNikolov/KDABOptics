import unittest

from .angle_sensitivity import Fleet,check,design,station,tasks
from .pass_assessment import decide
from .pass_interventions import spatial,inputs
from .pass_schedule import prepare
from .angle_sensitivity import decisions_for
import numpy as np


class SensitivityTests(unittest.TestCase):
    def test_development_only_reference(self):
        plan = design()
        self.assertEqual(plan['split'],'development')
        fleet = Fleet()
        for spec in (next(tasks()),list(tasks())[-1]):
            meta,scenes = prepare(fleet,spec,plan['namespace'],'development')
            key,scene = next(scenes)
            x = inputs(scene,spatial(scene,spec['sign']),200)
            obs,results = decisions_for(x)
            ref,base = decide(x)
            np.testing.assert_array_equal(results['joint5'],base['joint5'])
            for k in results:
                np.testing.assert_array_equal(obs['origin'][k],ref['origin']['joint5'])

    def test_sensitivity_guard(self):
        fleet = Fleet()
        spec = next(tasks())
        r = station(fleet,spec,design())
        check(spec,r)
        m = r['profiles']['nominal']['0']['methods']['angle90']
        m['time'][0] = .2
        with self.assertRaises(ValueError):
            check(spec,r)
