from collections import Counter
from copy import deepcopy
import unittest

import numpy as np

from flight import Fleet
from . import motion_transfer as sim
from .reserve_protocol import identifier


class MotionTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fleet = Fleet()
        dev = list(sim.schedule.tasks())
        cls.circuit,cls.maneuver = dev[24],dev[-2]
        cls.source = ('motion917-dev-only-tests','development')

    def test_disjoint(self):
        specs = list(sim.tasks())
        self.assertEqual(Counter(s['family'] for s in specs),dict(circuit=720,maneuver=720))
        self.assertEqual(len(set(map(identifier,specs))),1440)
        for spec,namespace,split in ((specs[0],'other','development'),(self.maneuver,sim.TAG,'development'),
                                     (self.circuit,'other','prospective')):
            with self.assertRaises(ValueError):
                sim.measurements(self.fleet,spec,namespace,split)

    def test_nominal_matches_reference_and_only_position_replaced(self):
        for spec in (self.circuit,self.maneuver):
            meta,scenes = sim.measurements(self.fleet,spec,*self.source)
            base,standard = sim.schedule.prepare(self.fleet,spec,*self.source)
            self.assertEqual(base,meta)
            for field,value in vars(dict(standard)['nominal']).items():
                np.testing.assert_equal(value,getattr(scenes['nominal'],field))
            replaced = scenes['replacement']
            gen = sim.schedule.stream_seed('sensors',self.source[0],spec)
            z = sim.sensor.innovations(np.random.default_rng(gen))
            w = sim.PROFILES['replacement']
            if spec['family']=='maneuver':
                untouched = sim.sensor.on_pass(sim.Pass(**meta['path']),z,w)
                for k,v in vars(untouched).items():
                    if k!='noise':
                        np.testing.assert_equal(getattr(replaced,k),v)
                np.testing.assert_equal(replaced.noise[:80],untouched.noise[:80])
                self.assertGreater(np.linalg.norm(replaced.noise[80:]-untouched.noise[80:]),1.)

    def test_prefix_only_and_original_gate(self):
        _,scenes = sim.measurements(self.fleet,self.circuit,*self.source)
        s = scenes['middle']
        delta = sim.shift.spatial(s,self.circuit['sign'])
        result = sim.evaluate(s,self.circuit['sign'])
        count = 0
        for ms in (0,200):
            x = sim.shift.inputs(s,delta,ms)
            pos = x.reports[sim.INDEX]
            codes,vec = sim.release(s.t,s.observed,pos)
            early,j = sim.select(codes,80)
            self.assertEqual(result['early'],early)
            for i,r in enumerate(result['first'][str(ms)]):
                if r is None:
                    self.assertEqual(j[i],-1)
                    continue
                k = j[i]
                self.assertEqual(codes[i,k],r['branch'])
                np.testing.assert_allclose(vec[i,k],r['vectors']['linked'],atol=1.e-7)
                if r['branch']==2:
                    continue
                count += 1
                w = slice(k+1-sim.motion_noise.LENGTH,k+1)
                v,_,_ = sim.motion_noise.estimate(s.t[None,w],s.observed[None,w],pos[i:i+1,w],s.exposure[None,w])
                for m in sim.METHODS:
                    np.testing.assert_allclose(v[m][0],r['vectors'][m],atol=1.e-7)
        self.assertGreater(count,0)

    def test_receipt_damage(self):
        spec = self.maneuver
        r = sim.station(self.fleet,spec,*self.source)
        sim.validate(spec,r)
        changed = deepcopy(r)
        del changed['profiles']['short']['first']['200']
        with self.assertRaises(ValueError):
            sim.validate(spec,changed)
        entries = r['profiles']['nominal']['first']['0']
        row = next(x for x in entries if x)
        row['vectors']['persistent'] = [np.nan,0.]
        with self.assertRaises(ValueError):
            sim.validate(spec,r)
