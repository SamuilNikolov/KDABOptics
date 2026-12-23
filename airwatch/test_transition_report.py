import unittest
from unittest.mock import patch

from . import check_transition as check
from .transition_report import controls,exposure,trials,panels


class TransitionTests(unittest.TestCase):
    def test_paired_arms(self):
        spec = next(trials.prior.tasks())
        r = trials.station(trials.Fleet(),spec)
        main,groups = [],[]
        stations = panels([(spec,r)],main,groups)
        self.assertEqual(len(stations),1)
        self.assertEqual(len(main),9*2*18*41)
        self.assertEqual(len(groups),3*4*18*6)
        sizes = {(x['family'],x['scope']):1 for x in groups}
        with patch.object(check,'N',{'circuit':1}):
            self.assertEqual(check.shifts(main,groups,sizes),len(main))
            main[0]['raw_same_gained'] = 1
            with self.assertRaises(ValueError):
                check.shifts(main,groups,sizes)
            main[0]['raw_same_gained'] = 0
            groups[0]['stations'] = 2
            with self.assertRaises(ValueError):
                check.shifts(main,groups,sizes)

    def test_control_inventory(self):
        def dummy(spec):
            n = 4800 if spec['actor'] in ('A320neo','B739') else 3000
            q = n*9//10 if spec['profile']=='both' else n-5
            return dict(packets=n,paired=q,methods={k:dict(
                active=1,starts=1,jumps=1,levels=0,blocks=0,clusters=1) for k in check.METHODS})
        _,tasks = controls.design()
        data = list(exposure((s,dummy(s)) for s in tasks))
        self.assertEqual(check.exposure(data),7365600)
        data[0]['starts_per_hour'] += .01
        with self.assertRaises(ValueError):
            check.exposure(data)
