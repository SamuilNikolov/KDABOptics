from copy import deepcopy
import unittest

import numpy as np

from flight import Fleet,sample
from .clock_campaign import measure,protocol,schedule,validate
from .clock_trial import EYE,TIMES,intervention,measurements,settings
from .reserve_protocol import identifier


class ClockTrialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fleet = Fleet()
        cls.spec = dict(actor='DA42',phase='crosswind',seed=1)
        cls.obj = measure(cls.fleet,cls.spec)

    def test_pairing_and_plan(self):
        self.assertEqual(len(list(schedule(protocol(8)))),320)
        self.assertEqual(len(list(settings())),180)
        validate(self.spec,self.obj)
        self.assertEqual(identifier(self.obj),identifier(measure(self.fleet,self.spec)))
        with self.assertRaises(ValueError):
            protocol(3)

    def test_interventions(self):
        track = self.fleet.tracks['DA42']
        station = 110.
        pos = sample(track,station+TIMES)[:,:3]-EYE
        p,shift,delta = intervention(track,station,'mixed',-1)
        np.testing.assert_allclose(p-delta,sample(track,station+TIMES-.2)[:,:3]-EYE)
        self.assertEqual(shift,-.2)
        np.testing.assert_allclose(delta,[0,-25,0])
        p,_,delta = intervention(track,station,'radial150',1)
        np.testing.assert_allclose(np.linalg.norm(p,axis=1)-np.linalg.norm(pos,axis=1),150.)
        self.assertIsNone(delta)
        p,_,delta = intervention(track,station,'along10',1)
        self.assertAlmostEqual(np.linalg.norm(delta),10.)
        np.testing.assert_allclose(p-delta,pos)

    def test_derivatives_tangent(self):
        u,v,e = measurements(self.fleet.tracks['DA42'],110.,self.spec)
        self.assertEqual(u.shape,e.shape)
        self.assertEqual(len(u),151)
        np.testing.assert_allclose((u*v).sum(axis=1),0.,atol=1.e-12)
        np.testing.assert_allclose(np.linalg.norm(u,axis=1),1.)

    def test_bad_receipts(self):
        for changes in (dict(shift_s=1.),dict(status='hidden'),dict(best_s=.3),
                        dict(low_s=-1.),dict(position_score=-1.),dict(up_error_m=1.e8)):
            broken = deepcopy(self.obj)
            broken['rows'][1].update(changes)
            with self.assertRaises(ValueError):
                validate(self.spec,broken)
