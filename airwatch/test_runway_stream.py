import json
import unittest

import numpy as np

from sitegeo import llh
from . import runway_camera as sim
from .arrival import ArrivalQueue
from .runway_stream import stream
from .test_runway_camera import clip,Flight


def events(data,t,points):
    frames = [dict(kind='frame',data=f,arrival_s=f['t']) for f in data['optical']]
    for stamp,(lon,lat,h) in zip(t,llh(points),strict=True):
        frames.append(dict(kind='report',arrival_s=stamp+.08,data=dict(id='A',t=stamp,lon=lon,lat=lat,h=h)))
    return json.loads(json.dumps(sorted(frames,key=lambda r:r['arrival_s']),allow_nan=False))


class RunwayStreamTests(unittest.TestCase):
    def test_batch_equivalence(self):
        d = clip()
        t,p,*_ = sim.inputs(Flight(),d,dict(clip='test',profile='nominal',seed=1))
        i = sim.CASES.index('range150')
        _,exposure,_,results = sim.infer(t,p,d['optical'],np.array(d['eye']))
        lo,hi,first = results['clock']
        out = list(stream(events(d,t,p[i]),ArrivalQueue(),'A',10,'clock'))
        json.dumps(out,allow_nan=False)
        self.assertEqual(len(out),45)
        for j,r in enumerate(out):
            self.assertFalse(r['identity_assigned'])
            self.assertGreaterEqual(r['decision_s']+1.e-8,exposure[j]+.25)
            for k,label in enumerate(sim.model.CHANNELS):
                np.testing.assert_allclose(r['channels'][label]['difference_m'],[lo[i,1,j,k],hi[i,1,j,k]],atol=1.e-6)
        j = next(j for j,r in enumerate(out) if r['channels']['range']['persistent_sign'])
        self.assertEqual(j,first[i,1,0])
        self.assertEqual(out[j]['channels']['range']['persistent_sign'],-1)

    def test_resets(self):
        d = clip()
        t,p,*_ = sim.inputs(Flight(),d,dict(clip='test',profile='nominal',seed=0))
        i = sim.CASES.index('range150')
        f = d['optical']
        f[np.searchsorted([r['t'] for r in f],t[3])]['observations'] = []
        for frame in f:
            if frame['t']>=t[6]:
                frame['epoch'] = 2
        out = list(stream(events(d,t,p[i]),ArrivalQueue(),'A',3,'sync'))
        self.assertEqual(out[3]['status'],'no_direction')
        self.assertEqual([r['channels']['range']['persistent_sign'] for r in out[4:9]],[0,0,0,0,1])

    def test_missing_and_invalid(self):
        d = clip()
        t,p,*_ = sim.inputs(Flight(),d,dict(clip='test',profile='nominal',seed=0))
        data = [e for e in events(d,t,p[0]) if e['kind']=='report']
        out = list(stream(data,ArrivalQueue(),'A',25,'wide'))
        self.assertEqual(len(out),45)
        self.assertTrue(all(r['status']=='no_exposure' for r in out))
        with self.assertRaises(ValueError):
            list(stream(data,ArrivalQueue(),'A',None,'wide'))
