import unittest
from unittest.mock import Mock

import numpy as np

from .coco_replay import Hybrid


class HybridTests(unittest.TestCase):
    def test_history_always_advanced(self):
        image = np.zeros((90,180,3),np.uint8)
        network = Mock()
        netbox = dict(model=None,box=[10.,20.,30.,40.],score=.51)
        network.run.side_effect = [[netbox],[]]
        pipeline = Hybrid(network)
        pipeline.propose = Mock()
        pipeline.propose.step.return_value = [dict(center_px=(60.,60.),width_px=20.,
                                                   height_px=10.,model=None,track=-1)]
        outputs = []
        for t in (0.,.1):
            generic = pipeline.detect(image)
            motion = pipeline.fallback(image,t)
            outputs.append(generic or motion)
        self.assertEqual(outputs[0],[netbox])
        self.assertEqual(outputs[1][0]['box'],[50.,55.,70.,65.])
        self.assertEqual(pipeline.propose.step.call_count,2)

    def test_no_new_box_without_motion(self):
        pipeline = Hybrid(Mock())
        image = np.full((80,160,3),80,np.uint8)
        self.assertFalse(pipeline.fallback(image,0.))
        self.assertFalse(pipeline.fallback(image,.1))
