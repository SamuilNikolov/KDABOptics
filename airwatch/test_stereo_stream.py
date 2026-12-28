import unittest
import numpy as np

from .stereo_stream import Stream, causal, scheduling
from .test_pixel_pair import FakeLens, detection


class CausalTests(unittest.TestCase):
    def test_no_lookahead(self):
        t=np.arange(61)/30.
        xyz=np.column_stack((300.+t*38.,t,-2.+t))
        np.testing.assert_allclose(causal(t,xyz,2.),[xyz[-1],[38.,1.,1.]],atol=1.e-9)
        with self.assertRaises(ValueError):
            causal(t,xyz,1.9)
        self.assertIsNone(causal(t,xyz,2.2))
        self.assertIsNone(causal(t[:10],xyz[:10],.3))

    def test_dropped_track(self):
        stream=Stream(FakeLens([0,0,0]),FakeLens([0,250,0]))
        for s in range(91):
            p=detection([1200.+s,0.,0.])
            result=stream.step(s,[dict(p,track=2)],[dict(p,track=8)])
        np.testing.assert_allclose(result,[[1290.,0.,0.],[30.,0.,0.]],atol=1.e-6)
        self.assertEqual(stream.paired,46)
        for s in range(91,97):
            result=stream.step(s,[dict(p,track=3)],[dict(p,track=8)])
        self.assertIsNone(result)

    def test_deadlines_include_queue(self):
        np.testing.assert_allclose(scheduling([8.,14.,9.,3.,7.],100),[8.,14.,13.,6.,7.])
