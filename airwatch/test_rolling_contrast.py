import json
import unittest

import numpy as np

from .angle_floor import decisions
from .block_contrast import N,RULES,decide
from .block_trials import Fleet,inputs,prepare,spatial,tasks
from .change_stream import Reporter
from .gap_evidence import Packet
from .receiver import Receiver
from .rolling_contrast import Companion,Rolling,SCREENED
from .test_receiver import values
from .test_receiver_gap import masked


class OnlineTests(unittest.TestCase):
    def test_match_independent_station_arrays(self):
        fleet = Fleet()
        checks = 0
        for spec in (next(tasks()),list(tasks())[-1]):
            _,scenes = prepare(fleet,spec,'kdab-block-test','development')
            for name,scene in scenes:
                if name not in ('quick','combined'):
                    continue
                x = inputs(scene,spatial(scene,1),200)
                t,r,p = x.stamps,x.rays,x.reports
                obs,arms = decisions(t,r,p)
                block,ok,hits = decide(t,r,p)
                for a in (0,4,5,11):
                    online = Companion()
                    source = Reporter()
                    for j,stamp in enumerate(t):
                        o = dict(track=1,ray_enu=r[j],eye_enu=np.zeros(3))
                        packet = Packet(stamp,scene.exposure[j],p[a,j],j,o,1)
                        row = source.push(packet,'unique')
                        result = online.push(packet,source,row['peak'],row)
                        json.dumps(result,allow_nan=False)
                        self.assertEqual(result['status']=='measured',obs['valid'][j])
                        if not obs['valid'][j]:
                            continue
                        base = arms['angle60']
                        self.assertEqual(result['angle60'],base['active'][a,j])
                        self.assertAlmostEqual(result['level_radius_m'],base['radius'][a,j],places=7)
                        b = result['block']
                        self.assertEqual(b is not None,ok[j])
                        if b is None:
                            continue
                        checks += 1
                        self.assertEqual(b['split_s'],t[j-6])
                        np.testing.assert_allclose(b['contrast_right_up_m'],block['delta'][a,j-N],atol=1.e-8)
                        self.assertEqual(b['active'],[k for k in RULES if hits[k][a,j]])
                        for k in SCREENED:
                            self.assertEqual(k in result['methods'],base['active'][a,j] or hits[k][a,j])
        self.assertEqual(checks,1760)

    def test_integration_and_loss(self):
        events = masked()
        rows = values(Receiver('A',contrast=True).run(events),'reports')
        ref = values(Receiver('A').run(events),'reports')
        for i,(r,old) in enumerate(zip(rows,ref,strict=True)):
            extra = r.pop('contrast')
            self.assertEqual(r,old)
            if 19<=i<36:
                self.assertIsNone(extra['block'])
        self.assertIn('gap_check',rows[23])

    def test_optical_identity_boundary(self):
        model = Rolling()
        for i in range(40):
            obs = dict(track=1,ray_enu=[0.,1.,0.],eye_enu=[0.,0.,0.])
            p = Packet(i/5,i/5,[10.,1200.,0.],i,obs,int(i>=19))
            self.assertEqual(model.push(p) is not None,15<=i<19 or i>=34)
        with self.assertRaises(ValueError):
            model.push(p)
