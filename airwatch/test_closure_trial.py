from contextlib import nullcontext,redirect_stdout
from datetime import timedelta
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from . import closure_trial as sim,closure_campaign as campaign


class Flight:
    def at(self,t):
        return dict(A=np.column_stack([20.*t,1000.+t,.07*t*t]))


def clip():
    return dict(actor='A',eye=[0.,0.,0.],targets=[[] for _ in range(480)],
                optical=[dict(t=i/30,observations=[]) for i in range(480)])


class PanelTests(unittest.TestCase):
    def test_noise_pairs_and_coherence(self):
        spec = dict(clip='test',seed=1)
        data = sim.block(Flight(),clip(),spec)
        sim.validate(spec,data)
        self.assertTrue(all(r['optical']['ray']['status']=='absent' for r in data))
        known = {(r['position'],r['case']):r for r in data}
        v = known['noisy','radial10']['expected']['35']['endpoints']
        self.assertGreater(np.linalg.norm(v),9.)
        for p in sim.INTEGRATED:
            x = known[p,p]['measured']['20']['linear']
            np.testing.assert_allclose(x,known['noisy','nominal']['measured']['20']['linear'],atol=1.e-6)
        data[-1]['measured']['20']['linear'][0] += .01
        with self.assertRaises(ValueError):
            sim.validate(spec,data)

    def test_match_reference(self):
        prior = []
        data = sim.block(Flight(),clip(),dict(clip='test',seed=1))
        for r in data[:48]:
            for k in sim.POINTS:
                prior.append(dict(position=r['position'],case=r['case'],intervals=20,method=k,
                                  expected=r['target'],**r['optical'][k]))
        sim.match(data,prior)
        prior[-1]['status'] = 'verified'
        with self.assertRaises(ValueError):
            sim.match(data,prior)

    def test_queue(self):
        with TemporaryDirectory() as tmp,patch.object(campaign,'lock',return_value=nullcontext()), \
             patch.object(campaign,'sequential') as run,redirect_stdout(io.StringIO()):
            root = Path(tmp)
            until = campaign.now()+timedelta(minutes=1)
            with patch.object(campaign,'ready',return_value=True):
                with self.assertRaises(ValueError):
                    campaign.queue(root,until)
                with patch.object(Path,'glob',return_value=range(1728)):
                    campaign.queue(root,until)
                run.assert_called_once_with(root,until,[('Closure909',288,campaign.run,(root/'Cadence836',))])
                (root/'Closure909').mkdir()
                with self.assertRaises(FileExistsError):
                    campaign.queue(root,until)
