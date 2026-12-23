import unittest
from collections import Counter
from copy import deepcopy

import numpy as np

from flight import Fleet
from . import confirm_measurements as study
from .pass_schedule import strata,tasks,station


METHODS = ('angle60','strict5','strict5_timed15x12')


class ConfirmationScheduleTests(unittest.TestCase):
    def test_counts_and_signs_without_sampling(self):
        controls = list(study.tasks('controls'))
        self.assertEqual(len(controls),4500)
        self.assertEqual(min(x['repeat'] for x in controls),50000)
        self.assertEqual(len({tuple(x.values()) for x in controls}),4500)
        shots = list(study.tasks('shifts'))
        self.assertEqual(Counter((x['family'],x['sign']) for x in shots),
                         {(f,s):n for f,n in [('circuit',800),('maneuver',810)] for s in (-1,1)})
        self.assertEqual(len({station(s) for s in shots}),3220)
        self.assertTrue({station(s) for s in shots}.isdisjoint(station(s) for s in tasks()))

    def test_kinematics_on_development_draws(self):
        rng = np.random.default_rng(341)
        for cell in strata('maneuver'):
            p,i = study.motion(rng,*cell)
            s = dict(family='maneuver',cell=cell,sign=1,replicate=0)
            r = dict(geometry=p.station(),path=vars(p).copy(),redraws=i)
            study.check_geometry(s,r)
            r['path']['period_s'] = 17.
            with self.assertRaises(ValueError):
                study.check_geometry(s,r)

    def test_development_measurements_only(self):
        fleet = Fleet()
        spec = dict(actor='DA42',repeat=0,profile='reset_switch')
        r = study.control(fleet,spec,METHODS)
        study.check_control(spec,r,METHODS)
        r['methods']['angle60']['blocks'] = 1
        with self.assertRaises(ValueError):
            study.check_control(spec,r,METHODS)
        for f in ('circuit','maneuver'):
            s = next(x for x in tasks() if x['family']==f)
            r = study.station(fleet,s,METHODS,'unit-test-development-only','development')
            study.check_shift(s,r,METHODS)
            x = deepcopy(r)
            x['profiles']['nominal']['0'][METHODS[-1]]['branch'][0] = 4
            with self.assertRaises(ValueError):
                study.check_shift(s,x,METHODS)
