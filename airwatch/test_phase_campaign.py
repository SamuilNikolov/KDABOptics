from copy import deepcopy
import unittest

from flight import Fleet
from .phase_campaign import measure,protocol,schedule,validate
from .reserve_protocol import identifier


class PhaseCampaignTests(unittest.TestCase):
    def test_only_balanced_development_schedule(self):
        plan = protocol(4)
        self.assertEqual(plan['split'],'development')
        tasks = list(schedule(plan))
        self.assertEqual(len(tasks),3200)
        self.assertEqual(len({identifier(s) for s in tasks}),3200)
        self.assertEqual(sum((-1)**s['seed'] for s in tasks),0)
        with self.assertRaises(ValueError):
            protocol(3)

    def test_measured_arms_and_tampering(self):
        spec = dict(actor='DA62',hz=1,phase='base',condition='time_jitter',seed=1)
        obj = measure(Fleet(),spec)
        validate(spec,obj)
        self.assertTrue(identifier(obj))
        for change in (dict(early_step=not obj['rows'][0]['early_step']),
                       dict(expected_m=5.),dict(optical_s=-1.),dict(adaptive_s=.5,step_s=None)):
            altered = deepcopy(obj)
            altered['rows'][0].update(change)
            with self.assertRaises(ValueError):
                validate(spec,altered)
