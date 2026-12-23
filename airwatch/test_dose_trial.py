import unittest

import numpy as np

from flight import Fleet
from .dose_campaign import validate
from .dose_report import level, panel
from .dose_trial import GRID,METRES,METHODS,doses,measure,observations,score
from .phase_inputs import scenario
from .phase_replay import packets
from .rapid_scale import Rapid


class DoseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fleet = Fleet()
        cls.spec = dict(actor='DA42',phase='crosswind',seed=2,condition='time_jitter',delay_ms=200)

    def test_exact_streaming_decisions(self):
        scene = scenario(self.fleet,'DA42','crosswind',5,2,'time_jitter')
        changes = doses(scene,1)
        trial = observations(scene,changes,200)
        for key in [('control',0),('az-30',25),('up',10),('lateral',8),('radial',150)]:
            j = GRID.index(key)
            delta = changes[j].copy()
            use = scene.t>=0
            delta[use] += scene.delayed[use]-scene.points[use]
            detector = Rapid()
            for i,packet in enumerate(packets(scene,delta)):
                x = detector.push(packet)
                if x is not None:
                    for k in METHODS:
                        self.assertEqual(trial['rules'][k]['active'][j,i],x['votes'][k]>=2)
        validate(self.spec,dict(geometry=scene.reference,**score(scene,changes,trial)))

    def test_fixed_offset_vs_bearing_following(self):
        scene = scenario(self.fleet,'DA42','rotation',5,0,'matched')
        delta = doses(scene,-1)
        self.assertFalse(delta[:,scene.t<0].any())
        fixed = delta[GRID.index(('az90',25))][scene.t>=0]
        self.assertLess(np.ptp(fixed,axis=0).max(),1.e-9)
        self.assertGreater(np.ptp(delta[GRID.index(('lateral',25))][scene.t>=0],axis=0).max(),.1)
        rows = list(panel([measure(self.fleet,self.spec)],'fast'))
        for i,r in enumerate(rows):
            self.assertEqual((r['direction'],r['metres']),GRID[i])
            if r['direction'] in ('control','radial'):
                self.assertEqual(r['paired'],0)
                self.assertIsNone(r['first_error_m_p95'])

    def test_level_requires_all_larger_doses(self):
        rows = [dict(metres=d,windows=100,hits=91) for d in METRES]
        self.assertEqual(level(rows,'hits'),3)
        rows[5]['hits'] = 89
        self.assertEqual(level(rows,'hits'),METRES[6])
        rows[-1]['hits'] = 89
        self.assertIsNone(level(rows,'hits'))
        with self.assertRaises(ValueError):
            level(rows[1:],'hits')
