"""Synthetic checks for reference-scale proposals on native image planes."""
import unittest
from unittest.mock import Mock,patch

import cv2
import numpy as np

from .infer import DetailDetector,classify_windows


def votes(patches):
    # Support each window to exercise both classification passes and fusion.
    return np.zeros((len(patches),15),'f')


class ReferenceSweepTests(unittest.TestCase):
    def test_requires_native_rank(self):
        for mode,scale in [('basic',1.),('split',1.),('rank',2/3)]:
            with self.assertRaises(ValueError):
                DetailDetector(votes,scale,mode,reference_sweep=True)

    def test_exact_parity_at_1280(self):
        frame = np.zeros((720,1280),'u1')
        moved = frame.copy()
        moved[330:354,600:648] = 180
        outputs = []
        for enabled in (False,True):
            net = Mock(side_effect=votes)
            detector = DetailDetector(net,mode='rank',reference_sweep=enabled)
            self.assertEqual(detector.detect(frame,0.),[])
            boxes = detector.detect(moved,.2)
            self.assertTrue(boxes)
            self.assertEqual(net.call_count,2)
            outputs.append(([np.stack(call.args[0]) for call in net.call_args_list],boxes))
        (inputs,a),(reference,b) = outputs
        for x,y in zip(inputs,reference):
            np.testing.assert_array_equal(x,y)
        self.assertEqual(len(a),len(b))
        for x,y in zip(a,b):
            for field in vars(x):
                np.testing.assert_array_equal(getattr(x,field),getattr(y,field))

    def test_native_windows_at_1920(self):
        detector = DetailDetector(votes,mode='rank',reference_sweep=True)
        blank = np.zeros((1080,1920),'u1')
        for t in (0.,.05,.1,.15):
            self.assertEqual(detector.detect(blank,t),[])
        moved = blank.copy()
        moved[490:530,945:996] = 187
        with patch.object(detector.sweep,'peaks',return_value=[(642,340)]) as peaks, \
                patch('airwatch.infer.classify_windows',wraps=classify_windows) as classify:
            boxes = detector.detect(moved,.2)
        self.assertTrue(boxes)
        # A transient appearing after four blank frames has attenuated motion
        # for ranking, but the classifier must see the full raw change.
        filtered = cv2.addWeighted(np.zeros_like(moved),.78,moved,.22,0)
        expected = cv2.resize(filtered,(1280,720),interpolation=cv2.INTER_AREA)
        np.testing.assert_array_equal(peaks.call_args.args[0],expected)
        self.assertEqual(peaks.call_args.kwargs,dict(limit=5,sensitive=True))
        self.assertEqual(classify.call_count,2)
        for call in classify.call_args_list:
            self.assertIs(call.args[1],detector.planes)
            for plane in call.args[1]:
                np.testing.assert_array_equal(plane,moved)
        windows = classify.call_args_list[0].args[2]
        self.assertEqual(windows,[(963.25,510.25,w) for w in (67.5,96.,144.,216.,324.,486.)])
        for box in boxes:
            np.testing.assert_allclose(box.center,[963.25,510.25])
            np.testing.assert_allclose(box.anchor,box.center)


if __name__=='__main__':
    unittest.main()
