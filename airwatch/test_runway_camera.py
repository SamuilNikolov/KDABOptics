import unittest

import numpy as np

from . import runway_camera as sim
from .test_runway_bounds import EYE


class Flight:
    def at(self,t):
        o,a,_ = sim.model.runways['07R']
        return dict(A=o+np.outer(100.+28.*t,a))


def clip():
    flight = Flight()
    times = np.arange(480)/30
    ray = flight.at(times)['A']-EYE
    ray /= np.linalg.norm(ray,axis=1,keepdims=True)
    frames = [dict(t=t,observations=[dict(eye_enu=EYE.tolist(),ray_enu=r.tolist())])
              for t,r in zip(times,ray,strict=True)]
    return dict(actor='A',optical=frames,eye=EYE.tolist(),targets=[['A'] for _ in frames])


class CameraTest(unittest.TestCase):
    def test_truth_after_inference_only(self):
        fleet = Flight()
        data = clip()
        spec = dict(clip='test',seed=0,profile='nominal')
        results = sim.evaluate(fleet,data,spec)
        sim.validate(spec,results)
        data['targets'] = [['B'] for _ in data['targets']]
        wrong = sim.evaluate(fleet,data,spec)
        sim.validate(spec,wrong)
        self.assertTrue(all(r['valid']==0 for r in wrong))
        self.assertTrue(any(r['valid']>0 for r in results))
        for key,r,y in zip(sim.keys(),results,wrong,strict=True):
            for label in ('first','fixed'):
                self.assertEqual(bool(r[label]),bool(y[label]))
                if r[label]:
                    for k in ('low','high','packet'):
                        self.assertEqual(r[label][k],y[label][k])
            if key==('clock','range150',3,'range'):
                self.assertGreater(r['first']['low'],0.)
            if key[0]=='sync' and 'late_' in key[1]:
                self.assertEqual(r['valid'],0)

    def test_missing_direction(self):
        data = clip()
        for frame,ids in zip(data['optical'],data['targets'],strict=True):
            frame['observations'].clear()
            ids.clear()
        spec = dict(clip='test',seed=1,profile='quick')
        rows = sim.evaluate(Flight(),data,spec)
        sim.validate(spec,rows)
        self.assertTrue(all(not x['first'] and not x['fixed'] and not x['ready'] for x in rows))
        with self.assertRaises(ValueError):
            sim.validate(spec,rows[:-1])
