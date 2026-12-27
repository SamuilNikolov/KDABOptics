import unittest
from pathlib import Path
import tempfile

import numpy as np

from . import coherence_run as run


class ReplayTests(unittest.TestCase):
    def test_assignments(self):
        self.assertEqual([run.role(i) for i in [0,72,180,1080]],
                         ['fit','calibrate','explore','blind'])
        self.assertFalse(set(run.TRAIN)&set(run.base.VIEWS))
        self.assertEqual(len(set(run.FIELDS)),len(run.FIELDS))
        pairs = {((s//3)%3,d) for s,d in map(run.schedule,range(18))}
        self.assertEqual(len(pairs),18)

    def test_prefix(self):
        audit = dict(eye=(0.,0.,0.),views=[],fixes=[],arrival=[])
        for i in range(7):
            audit['fixes'].append((i,(50*i-15*(i>=3),100,0),(50,0,0)))
            audit['views'].append((i,(1.,0.,0.),1.))
            audit['arrival'].append(i+.1+.5*(i>=3))
        row = run.features(audit,3,6)
        self.assertAlmostEqual(row[1],.5)
        for key in ('fixes','views','arrival'):
            audit[key][-1] = None
        self.assertEqual(row,run.features(audit,3,6))
        with self.assertRaises(ValueError):
            run.features(audit,3,5)

    def test_stress(self):
        seed,_ = run.schedule(0)
        scene = (None,None,[dict(t=0.)])
        v = np.tile([45.,0.,0.],(16,1))
        source = dict(pulse=np.arange(16),velocity=v,axis=v/45,point=np.zeros_like(v))
        from unittest.mock import patch
        with patch.object(run.base,'variants',return_value=[('step',7.,source,None,None)]):
            rows = {c:d for c,_,d,_,_ in run.variants(scene,'x',seed)}
        self.assertLess(rows['clear']['point'][0,0],0)
        self.assertEqual(rows['clear']['point'][-1,0],0)
        self.assertLess(rows['severe']['point'][-1,0],-45*.65)
        self.assertNotEqual(rows['mixed']['velocity'][-1,0],45.)
        self.assertTrue(np.all(source['point']==0))

    def test_store(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'batch.npz'
            rows = np.zeros((len(run.TRAIN),len(run.CASES),3,2,len(run.FIELDS)),dtype='<f4')
            np.savez(path,index=0,rows=rows)
            run.load_one(path,0)
            with self.assertRaises(ValueError):
                run.load_one(path,1)
            (Path(root)/'STOP').touch()
            self.assertTrue(run.stopped(Path(root)/'sub'))
