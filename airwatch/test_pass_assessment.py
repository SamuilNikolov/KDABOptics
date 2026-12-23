from copy import deepcopy
import unittest

import numpy as np

from .pass_assessment import CASES,decide,evaluate,metrics
from .pass_interventions import inputs,spatial
from .pass_validation import check
from .pass_measurements import Noise,innovations,on_pass
from .test_analytic_pass import EXAMPLE
from .test_pass_measurements import FixtureRandom


def fixture():
    draws = innovations(FixtureRandom())
    scene = on_pass(EXAMPLE,draws,Noise(0.,0.,0.,0.,0.,0.))
    delta = spatial(scene,1)
    return scene,delta,decide(inputs(scene,delta,0))


class AssessmentTests(unittest.TestCase):
    def test_first_change_before_average_settles(self):
        s,d,decisions = fixture()
        score = evaluate(s,d,*decisions,('peak','change5','joint5'))
        check(score,('peak','change5','joint5'))
        self.assertGreaterEqual(score['fixed_time'],5.)
        r = score['methods']['change5']
        hits = metrics(r)
        j = CASES.index(('vertical',50))
        self.assertEqual(r['onset_delta'][j],0.)
        self.assertLess(r['estimate_error'][j],3.)
        self.assertGreater(r['first_error'][j],25.)
        self.assertLess(abs(r['altitude_jump_error'][j]),1.)
        self.assertTrue(hits['prompt_accurate'][j])
        self.assertTrue(hits['follow5'][j])
        self.assertFalse(hits['signed'][CASES.index(('radial',150))])
        self.assertFalse(hits['fit'][CASES.index(('ramp',2))])
        self.assertTrue(all(v is None for v in score['methods']['peak']['onset_delta']))
        for m in score['methods'].values():
            self.assertIsNone(m['time'][0])
            self.assertFalse(m['early'])

    def test_decisions_unaffected_by_reference_labels(self):
        s,d,decisions = fixture()
        base = evaluate(s,d,*decisions,('joint5',))
        other = evaluate(s,-d,*decisions,('joint5',))
        a,b = (r['methods']['joint5'] for r in (base,other))
        for field in ('time','estimate','onset_delta','early','follow_time'):
            self.assertEqual(a[field],b[field])
        self.assertNotEqual(a['aligned'],b['aligned'])
        self.assertTrue(np.any(metrics(a)['signed']))
        modified = deepcopy(a)
        modified['time'][0] = 1.
        self.assertFalse(metrics(modified)['paired'].any())
        self.assertTrue(metrics(modified)['raw'].any())
        modified = deepcopy(a)
        modified['early'] = True
        self.assertFalse(metrics(modified)['paired'].any())

    def test_no_second_try_or_imputed_followup(self):
        s,d,(obs,flags) = fixture()
        i = CASES.index(('vertical',25))
        flags['peak'][i] = False
        flags['peak'][i,-1] = True
        r = evaluate(s,d,obs,flags,('peak',))['methods']['peak']
        self.assertEqual(r['time'][i],round(s.exposure[-1],7))
        self.assertIsNone(r['follow_error'][i])
        self.assertFalse(metrics(r)['followed'][i])
        self.assertFalse(metrics(r)['prompt_accurate'][i])
        flags['peak'][i,61] = True
        with self.assertRaises(ValueError):
            evaluate(s,d,obs,flags,('peak',))

    def test_corrupted_measurements(self):
        s,d,decisions = fixture()
        r = evaluate(s,d,*decisions,('peak','joint5'))
        for field,value in [('time',-1.),('aligned',True),('follow_error',0.),('onset_delta',0.)]:
            bad = deepcopy(r)
            bad['methods']['peak'][field][0] = value
            with self.assertRaises(ValueError):
                check(bad,('peak','joint5'))
        bad = deepcopy(r)
        bad['fixed_error'][0] += 10.
        with self.assertRaises(ValueError):
            check(bad,('peak','joint5'))
