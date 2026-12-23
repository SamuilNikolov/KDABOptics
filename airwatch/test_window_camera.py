import unittest

from flight import Fleet
from . import window_camera as trial


class WindowCameraTests(unittest.TestCase):
    def test_camera_motion_and_truth_isolation(self):
        fleet = Fleet()
        times = [i/30 for i in range(480)]
        actor = 'DA42'
        import numpy as np
        x = fleet.at(np.array(times))[actor][:,:3]
        u = x/np.linalg.norm(x,axis=1,keepdims=True)
        frames = [dict(t=t,observations=[dict(eye_enu=[0.,0.,0.],ray_enu=r)]) for t,r in zip(times,u)]
        clip = dict(eye=[0.,0.,0.],optical=frames,targets=[[actor] for _ in times],actor=actor)
        spec = dict(clip='window-camera-test',seed=5,profile='nominal')
        record = trial.evaluate(fleet,clip,spec)
        trial.validate(spec,record)
        missing = trial.evaluate(fleet,dict(clip,targets=[[None] for _ in times]),spec)
        trial.validate(spec,missing)
        for k in trial.model.METHODS:
            for c in trial.CASES:
                a,b = [r[k]['12'][c] for r in (record,missing)]
                self.assertEqual(a['fixed']['lower'],b['fixed']['lower'])
                self.assertFalse(b['fixed']['geometry'])
                self.assertEqual(a['first'] is None,b['first'] is None)
                if c in ('noisy','ahead','delay'):
                    self.assertFalse(a['first'] and a['first']['valid'])
        record['nearest']['18']['side100']['fixed']['lower'] += 1
        with self.assertRaises(ValueError):
            trial.validate(spec,record)
