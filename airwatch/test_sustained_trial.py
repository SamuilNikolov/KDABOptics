import unittest

import numpy as np

from flight import Fleet
from . import dose_trial
from .sustained_trial import GRID, FOLLOW_S, generate, score, base
from .sustained_grid import run


class StationTests(unittest.TestCase):
    def setUp(self):
        self.fleet = Fleet()
        self.spec = dict(actor='DA62',phase='crosswind',condition='short_memory',seed=1,delay_ms=200)

    def test_exact_first_sign_and_lag(self):
        old = base(dose_trial.measure(self.fleet,self.spec))
        scene,delta,points = generate(self.fleet,self.spec)
        obs,active = run(scene.t,scene.observed,points)
        latest = score(scene,delta,obs,active)
        for k,values in old.items():
            self.assertEqual(values,{q:latest[k][q] for q in values})
        for result in latest.values():
            for j,t in enumerate(result['first_s']):
                a = result['follow_s'][j]
                if t<0:
                    self.assertEqual(a,-1.)
                    continue
                i = int(np.argmin(np.abs(scene.exposure-t)))
                end = np.searchsorted(scene.t,scene.t[i]+FOLLOW_S)
                if end==len(scene.t):
                    self.assertEqual(a,-1.)
                else:
                    self.assertAlmostEqual(a,scene.exposure[end],places=5)

    def test_secondary_indication_does_not_change_measurement(self):
        spec = dict(self.spec,condition='quick6',delay_ms=0)
        scene,delta,p = generate(self.fleet,spec)
        obs,active = run(scene.t,scene.observed,p)
        i = GRID.index(('lateral',25))
        hit = int(np.searchsorted(scene.t,1.))
        active['nominal11'] = active['peak'].copy()
        active['peak'][i] = False
        active['nominal11'][i] = False
        active['nominal11'][i,hit] = True
        output = score(scene,delta,obs,active)
        a = output['nominal11']
        self.assertFalse(a['peak_supported'][i])
        self.assertAlmostEqual(a['first_estimate'][i],np.linalg.norm(obs['center'][i,hit]),places=5)
        self.assertFalse(a['still_active'][i])
        self.assertGreater(a['follow_s'][i],a['first_s'][i])
        self.assertEqual(output['peak']['first_s'][i],-1.)
