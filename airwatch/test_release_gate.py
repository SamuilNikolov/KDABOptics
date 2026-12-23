from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from . import gate_controls as control,gate_trials as study,gate_batch,weather_campaign
from .release_gate import METHODS,BASELINES,release,evidence,first
from .scale_trials import prior


class GateTests(unittest.TestCase):
    def test_truncated_inputs_and_timing(self):
        t = np.arange(90)*.2
        a = t*.03
        rays = np.stack((np.sin(a),np.cos(a),np.zeros_like(t)),axis=1)
        p = np.tile(1200.*rays,(4,1,1))
        p[:,40:,2] += np.array([10.,15.,20.,50.])[:,None]
        x = evidence(t,rays,p)
        self.assertTrue(np.all(x['timed']<=x['raw']+1.e-7))
        for stop in (38,43,47,52):
            y = evidence(t[:stop],rays[:stop],p[:,:stop])
            for m in METHODS:
                np.testing.assert_array_equal(release(x,m)[:,:stop],release(y,m))
        for b in BASELINES[1:]:
            self.assertTrue((release(x,b+'_timed15')>0).any())
            self.assertFalse(((release(x,b+'_timed15')>0)&(release(x,b+'_raw15')==0)).any())
        sample = first(x,'strict5_refit',40)
        self.assertTrue(sample[1][-1])
        self.assertAlmostEqual(sample[-1][-1,-1],50.)

    def test_level_survives_rejection(self):
        on = np.ones((1,3),bool)
        x = dict(jump=on,level=on,flags={'strict5':on},supported=on,
                 change=np.zeros_like(on),raw=np.zeros_like(on))
        self.assertTrue((release(x,'strict5')==1).all())
        self.assertTrue((release(x,'strict5_raw15')==2).all())

    def test_preserve_earlier_control_and_shift(self):
        fleet = study.Fleet()
        data = list(control.packets(fleet,'C172P',3,'reset6'))
        a = control.summarize(data,*control.replay(data))
        b = control.scale_controls.previous
        old = b.summarize(data,*b.replay(data))
        for m in BASELINES:
            for field in ('active','starts','clusters'):
                self.assertEqual(a['methods'][m][field],old['methods'][m][field])
        spec = next(study.tasks())
        _,scenes = study.prepare(fleet,spec,study.TAG,'development')
        s = prior.profiles(scenes)['quick']
        delta = study.spatial(s,1)
        x = study.inputs(s,delta,200)
        before = prior.assess(s,delta,*prior.estimate(x))
        obs = evidence(x.stamps,x.rays,x.reports[study.INDEX])
        now = study.assess(s,delta[study.INDEX],obs)
        for m in BASELINES:
            for k in ('time','aligned','error'):
                self.assertEqual(now[m][k],[before[m][k][i] for i in study.INDEX])

    def test_gate_station_audit(self):
        spec = list(study.tasks())[-1]
        r = study.station(study.Fleet(),spec)
        study.validate(spec,r)
        r['profiles']['nominal']['0']['strict5_raw15']['branch'][0] = 4
        with self.assertRaises(ValueError):
            study.validate(spec,r)

    def test_no_batch_without_completed_previous_receipts(self):
        with TemporaryDirectory() as temp,patch.object(weather_campaign,'LOGS',Path(temp)/'locks'), \
                patch.object(gate_batch,'ready',return_value=True),patch.object(gate_batch,'sequential') as launch:
            root = Path(temp)
            until = gate_batch.now()+timedelta(minutes=2)
            with self.assertRaises(ValueError):
                gate_batch.batch(root,until)
            (root/'Gate901.out').touch()
            with self.assertRaises(FileExistsError):
                gate_batch.batch(root,until)
            launch.assert_not_called()
