import json
import unittest
import numpy as np

from flight import Fleet
from .change_stream import Reporter
from .gap_evidence import Packet
from .gate_stream import Stream
from .gate_trials import inputs,prepare,spatial,tasks
from .receiver import Receiver
from .release_gate import evidence,release
from .rolling_contrast import Companion
from .test_receiver import values
from .test_receiver_gap import masked


class ReleaseStreamTests(unittest.TestCase):
    def test_against_array_evidence(self):
        fleet = Fleet()
        methods = ('strict5_timed15x12','cautious14_raw12','strict5_step21','cautious14_refit')
        seen = set()
        for s in [list(tasks())[3],list(tasks())[-1]]:
            _,scenes = prepare(fleet,s,'release-unit-test','development')
            scene = dict(scenes)['quick']
            x = inputs(scene,spatial(scene,1),0)
            t,r,p = x.stamps,x.rays,x.reports[[0,2,4,5,10,29]]
            obs = evidence(t,r,p)
            truth = {m:release(obs,m) for m in methods}
            for i in range(len(p)):
                src,comparison = Reporter(),Companion()
                streams = {m:Stream(m) for m in methods}
                for j,u in enumerate(t):
                    ray = dict(track=2,ray_enu=r[j],eye_enu=np.zeros(3))
                    packet = Packet(u,scene.exposure[j],p[i,j],j,ray,1)
                    row = src.push(packet,'unique')
                    peak = row['peak']
                    state = comparison.push(packet,src,peak,row)
                    for m,stream in streams.items():
                        reported = stream.push(packet,peak,state)
                        json.dumps(reported,allow_nan=False)
                        self.assertLessEqual(len(stream.rows),31)
                        code = truth[m][i,j]
                        seen.add(int(code))
                        self.assertEqual(reported.get('source'),(None,'jump','level','block')[code])
                        self.assertEqual(reported['active'],bool(code))
                        if code:
                            ref = obs['center' if code==2 else 'refit'][i,j]
                            np.testing.assert_allclose(reported['right_up_m'],ref,atol=1.e-7)
        self.assertEqual(seen,{0,1,2,3})

    def test_no_change_to_other_reports(self):
        events = masked()
        before = list(Receiver('A',bounds=True).run(events))
        after = list(Receiver('A',bounds=True,gate='strict5_raw12').run(events))
        for i,r in enumerate(values(after,'reports')):
            gate = r.pop('gate')
            if 19<=i<27:
                self.assertFalse(gate['active'])
            if 27<=i<38:
                self.assertEqual(gate['estimate'],'rolling_mean')
        self.assertEqual(before,after)
        with self.assertRaises(ValueError):
            Receiver('A',gate='default')
