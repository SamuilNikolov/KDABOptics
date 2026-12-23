from copy import deepcopy
import unittest

import numpy as np

from flight import Fleet
from . import sustained_trial
from .check_joint_sensitivity import cell
from .joint_sensitivity import GRID,POLICIES,compare,generate,score
from .joint_sensitivity_report import summarize


class SensitivityTests(unittest.TestCase):
    def test_preserved_clock_and_step_estimate(self):
        fleet = Fleet()
        spec = dict(actor='A320neo',seed=0,phase='liftoff',condition='matched',delay_ms=0)
        scene,delta,p = generate(fleet,spec)
        observed,active = compare(scene.t,scene.observed,p)
        result = score(scene,delta,observed,active)
        ref = sustained_trial.measure(fleet,spec)['peak']
        self.assertEqual({k:result['peak'][k] for k in ref},ref)
        j = GRID.index(('up',50))
        r = result['change5']
        self.assertTrue(r['onset_exact'][j])
        self.assertEqual(r['origin'][j],80)
        self.assertAlmostEqual(r['first_s'][j],scene.exposure[82],places=6)
        self.assertLess(r['jump_error'][j],8.)
        self.assertLess(r['optical_error'][j],r['mean_onset_error'][j])
        # Reference-only changes must not select the onset or replace the first hit.
        other = score(scene,np.zeros_like(delta),observed,active)
        for m in POLICIES:
            for k in ('first_s','origin','follow_s','first_estimate','onset_exact'):
                self.assertEqual(result[m][k],other[m][k])
            self.assertFalse(any(other[m]['aligned']))

    def test_followup_and_empty_fit_denominators(self):
        fleet = Fleet()
        spec = dict(actor='DA62',seed=3,phase='downwind',condition='long6',delay_ms=0)
        scene,delta,p = generate(fleet,spec)
        result = score(scene,delta,*compare(scene.t,scene.observed,p))
        rows = list(summarize([result],'long6',0))
        self.assertEqual(len(rows),len(POLICIES)*len(GRID))
        for r in rows:
            cell(r,1)
        damaged = deepcopy(rows[0])
        damaged['raw_change'] = 1
        with self.assertRaises(ValueError):
            cell(damaged,1)
        damaged = deepcopy(rows[0])
        damaged['optical_error_p50'] = '7.2'
        with self.assertRaises(ValueError):
            cell(damaged,1)
