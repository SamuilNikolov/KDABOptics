from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from . import native_pair as npair


class NativePairTests(unittest.TestCase):
    def test_order_balances_positions_and_neighbours(self):
        cases = {}
        for actor,phase,coat,edge,method in npair.schedule():
            cases.setdefault((actor,phase,coat),[]).append((edge,method))
        self.assertEqual(len(cases),20)
        neighbours = Counter()
        for arms in cases.values():
            self.assertCountEqual(arms,npair.ARMS)
            neighbours.update(zip(arms,arms[1:]))
        for column in zip(*cases.values()):
            self.assertEqual(set(Counter(column).values()),{5})
        self.assertEqual(len(neighbours),12)
        self.assertEqual(set(neighbours.values()),{5})

    def test_mismatch(self):
        a = SimpleNamespace(scene=np.arange(540)/30,ray=np.ones(18))
        b = SimpleNamespace(scene=a.scene.copy(),ray=a.ray.copy())
        with patch.object(npair,'camera',lambda rec:rec.ray):
            npair.match(((a,{}),(b,{})))
            with self.assertRaises(ValueError):
                npair.match(((a,{}),(b,{'weather':'Clear'})))
            b.ray[2] += 1.e-4
            with self.assertRaises(ValueError):
                npair.match(((a,{}),(b,{})))
            b.ray = a.ray
            b.scene[50] += .001
            with self.assertRaises(ValueError):
                npair.match(((a,{}),(b,{})))

    def test_reuse_checks_identity_clock_and_content(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder)/'run.json'
            key = dict(plan='p',clip='same',method='rank')
            scene = [0.,.1]
            values = [dict(frame=i,t=t,observations=[]) for i,t in enumerate(scene)]
            with self.assertRaises(ValueError):
                npair.replay(dest,key,scene,lambda:values[:-1])
            self.assertFalse(dest.exists())
            checksum = npair.replay(dest,key,scene,lambda:values)
            self.assertEqual(npair.replay(dest,key,scene,self.fail),checksum)
            with self.assertRaises(ValueError):
                npair.replay(dest,dict(key,plan='changed'),scene,self.fail)
            with self.assertRaises(ValueError):
                npair.replay(dest,key,[0.,.2],self.fail)
            dest.write_text(dest.read_text().replace('0.1','0.2'))
            with self.assertRaises(ValueError):
                npair.replay(dest,key,scene,self.fail)

    def test_bind_requires_original_sources(self):
        with TemporaryDirectory() as temp,patch.object(npair,'manifest') as manifest:
            folder = Path(temp)/'study'
            manifest.return_value = dict(sources={'clip':'original'})
            npair.bind(folder,True)
            manifest.return_value = dict(sources={'clip':'different'})
            with self.assertRaises(ValueError):
                npair.bind(folder,True)
