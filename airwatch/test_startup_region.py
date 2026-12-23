from dataclasses import replace
import unittest

import numpy as np

from .gap_evidence import Packet
from .region_stream import RollingRegion
from .startup_region import Startup,factors
from .startup_controls import evaluate


def data():
    for i in range(160):
        x = 35. if 10<=i<35 or i>=60 else 0.
        obs = dict(eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.],track=1)
        yield Packet(i*.2,i*.2,np.array([x,1800.,0.]),i,None if i==75 else obs,1)


class StartupTests(unittest.TestCase):
    def test_reproduces_existing_policies(self):
        old = {k:RollingRegion(method=k) for k in ('nominal','roughness','minimum')}
        engine = Startup()
        for p in data():
            result = engine.push(p)
            for k,ref in old.items():
                baseline = ref.push(p)
                r = result and result['outcomes'][k]
                self.assertEqual(bool(r and r['measured']),baseline['status']=='measured')
                if r and r['measured']:
                    self.assertEqual(r['active'],baseline['persistent'])
                    self.assertEqual(r['inflation'],baseline['inflation'])
        for row in evaluate(data()):
            self.assertEqual(row['measured'],row['cold']+row['roughness']+row['ready'])
            self.assertLessEqual(row['clusters'],row['episodes'])
            self.assertLessEqual(row['episodes'],row['active'])

    def test_provisional_scales_and_resets(self):
        self.assertEqual(factors(None,None)['guarded'],1.5)
        self.assertEqual(factors(2.,None)['guarded'],2.)
        self.assertEqual(factors(2.,1.1)['guarded'],1.1)
        with self.assertRaises(ValueError):
            factors(.1,2.)
        engine = Startup()
        stream = list(data())
        rows = [engine.push(p) for p in stream[:70]]
        self.assertEqual(rows[-1]['stage'],'ready')
        self.assertIsNone(engine.push(replace(stream[70],epoch=2)))
        for p in stream[71:75]:
            self.assertIsNone(engine.push(replace(p,epoch=2)))
