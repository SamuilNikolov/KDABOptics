import unittest
from unittest.mock import Mock
import numpy as np
from .coco_lazy import Deferred


class DeferredTests(unittest.TestCase):
    def test_missing_after_direct(self):
        network = Mock()
        frame = np.zeros((100,160,3),np.uint8)
        network.run.side_effect = [[dict(score=.6)],[],[]]
        reader = Deferred(network)
        box = dict(box=[10.,20.,50.,35.])
        reader.proposal = Mock(return_value=box)
        self.assertTrue(reader.step(frame,1.)[1])
        self.assertEqual(reader.proposal.call_count,0)
        self.assertEqual(reader.step(frame,1.1),([box],False))
        self.assertEqual(reader.proposal.call_count,2)
        self.assertEqual(reader.step(frame,1.2),([box],False))
        self.assertEqual(reader.proposal.call_count,3)
        with self.assertRaises(ValueError):
            reader.step(frame,1.1)

    def test_missing_history_suppresses(self):
        net = Mock()
        net.run.return_value = []
        reader = Deferred(net)
        frame = np.zeros((100,160,3),np.uint8)
        box = dict(box=[10.,20.,50.,35.])
        reader.proposal = Mock(side_effect=[None,box,box])
        for t in (1.,1.1,3.):
            self.assertEqual(reader.step(frame,t),([],False))
        self.assertEqual(reader.proposal.call_count,3)
