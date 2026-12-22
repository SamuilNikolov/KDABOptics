"""Tiny in-memory mask pairs. No capture access, model training or exports."""
import importlib.util
import unittest
from unittest.mock import patch

import cv2
import numpy as np

if importlib.util.find_spec('torch'):
    import torch
    from .paired_masks import paired_batch,contour_loss,run
    from .weather_data import TRAIN,VALIDATION,TEST


@unittest.skipUnless(importlib.util.find_spec('torch'),'training dependencies optional')
class PairedMaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(torch.set_num_threads,torch.get_num_threads())
        cls.addClassCleanup(cv2.setNumThreads,cv2.getNumThreads())
        torch.set_num_threads(1)
        cv2.setNumThreads(1)

    def test_train_only_before_loading(self):
        with patch('airwatch.paired_masks.load') as load:
            for groups in ([],TRAIN*2,*[(TRAIN[0],g) for g in (*VALIDATION,*TEST,'CoatStep')]):
                with self.assertRaises(ValueError):
                    run('Synthetic',groups=groups)
            for weight in (0.,-1.,np.nan,np.inf):
                with self.assertRaises(ValueError):
                    run('Synthetic',consistency=weight)
            load.assert_not_called()

    def test_deterministic_pairs_and_shared_noise(self):
        raw = np.random.default_rng(8).integers(0,220,(2,2,112,192),dtype='u1')
        mask = np.zeros((2,2,56,96),'u1')
        mask[1,0,21:34,18:76] = 255
        data = dict(raw=raw,mask=mask)
        x,y = paired_batch(data,[0,1],np.random.default_rng(210))
        a,b = paired_batch(data,[0,1],np.random.default_rng(210))
        self.assertTrue(torch.equal(x,a) and torch.equal(y,b))
        self.assertEqual(x.shape,(4,2,56,96))
        self.assertEqual(y.shape,(2,1,56,96))
        self.assertTrue(x.is_contiguous(memory_format=torch.channels_last))
        self.assertTrue(torch.equal(x[0],x[1]))
        self.assertFalse(torch.equal(x[2],x[3]))
        self.assertTrue(y[0].sum()==0 and y[1].sum()>0)

    def test_only_contour_disagreement_is_penalized(self):
        target = torch.zeros(2,1,12,12)
        target[0,0,3:9,3:9] = 1
        logits = torch.zeros(4,1,12,12)
        logits[1,0,5,5] = 2
        logits[3] = 1
        self.assertEqual(contour_loss(logits,target).item(),0.)
        logits[1,0,3,4] = 2
        logits.requires_grad_()
        loss = contour_loss(logits,target)
        self.assertGreater(loss.item(),0.)
        loss.backward()
        self.assertEqual(torch.count_nonzero(logits.grad).item(),2)
        self.assertTrue(logits.grad[0,0,3,4]<0<logits.grad[1,0,3,4])
        with self.assertRaises(ValueError):
            contour_loss(logits[:3],target)

    def test_per_pair_normalization(self):
        target = torch.zeros(2,1,12,12)
        target[0,0,3:9,3:9] = 1
        target[1,0,4:6,5:7] = 1
        logits = torch.zeros(4,1,12,12)
        logits[1] = 1
        logits[3] = -2
        expected = (logits[1::2,:,0,0].sigmoid()-.5).square().mean()
        torch.testing.assert_close(contour_loss(logits,target),expected)


if __name__=='__main__':
    unittest.main()
