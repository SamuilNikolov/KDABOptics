from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from . import outline_bench as bench


class OutlineTests(TestCase):
    def test_descriptors_exclude_raster_and_failed_segmentations(self):
        x = np.zeros((10,8,1344),'f')
        x[:,:6,0] = 1
        x[:,7,1] = 1
        data = bench.descriptors(x,32)
        self.assertEqual(data.shape,(32+bench.WARMUP,1344))
        self.assertTrue((data[:,0]==1).all())
        with self.assertRaises(ValueError):
            bench.descriptors(x,33)
        with self.assertRaises(ValueError):
            bench.descriptors(x,40)

    def test_balanced_order(self):
        cycle = [bench.order(i) for i in range(8)]
        for row in cycle:
            self.assertEqual(set(row),set(bench.ARMS))
        for col in zip(*cycle):
            self.assertEqual(set(col),set(bench.ARMS))

    def test_probability_check(self):
        a = np.eye(5,dtype='f')
        b = a.copy()
        b[2] = a[1]
        r = bench.compare(a,b)
        self.assertEqual((r['leader_changes'],r['over_1e_minus_5']),(1,1))
        for bad in (a[:-1],a*2,np.full_like(a,np.nan)):
            with self.assertRaises(ValueError):
                bench.compare(a,bad)

    def test_portable_replay_integrity(self):
        x = np.zeros((bench.WARMUP+8,1344),'f')
        x[:,0] = 1
        models = {f+'811':f.encode() for f in bench.FAMILIES}
        probabilities = {k:np.full((8,5),.2,'f') for k in models}
        with TemporaryDirectory() as root:
            bundle = Path(root)/'sample'
            bench.export(bundle,[811],x,models,probabilities)
            seeds,inputs,blobs,reference = bench.restore(bundle)
            self.assertEqual(seeds,[811])
            np.testing.assert_array_equal(x,inputs)
            self.assertEqual(blobs,models)
            for k in probabilities:
                np.testing.assert_array_equal(reference[k],probabilities[k])
            (bundle/'Twin811.onnx').write_bytes(b'different')
            with self.assertRaisesRegex(ValueError,'changed'):
                bench.restore(bundle)
