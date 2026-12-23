import unittest
import numpy as np

from sitegeo import llh
from .integrity import Feed
from .step_replay import events,packets


def setup(offset,missing=()):
    feed = Feed()
    frames = []
    for i in range(300):
        t = i/30
        point = np.array([0.,1000.+35.*t,0.])
        if i%6==0 and i not in missing:
            x,y,h = llh(point+(np.array(offset) if i>=150 else 0.))
            feed.add(dict(id='A',t=t,lon=float(x),lat=float(y),h=float(h)))
        o = dict(track=1,eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.])
        frames.append(dict(t=t,observations=[o]))
    return frames,feed


class ReplayTests(unittest.TestCase):
    def test_causal_peak(self):
        frames,feed = setup([20.,0.,-10.])
        result,_ = events(frames,feed,5)
        for order in result:
            event, = result[order]
            self.assertEqual(event['onset_s'],5.)
            self.assertAlmostEqual(event['decision_s'],5.6)
            self.assertTrue(event['transverse_supported'])
            np.testing.assert_allclose(event['enu_m'],[20.,0.,-10.],atol=1.e-6)
        before,_ = events(frames[:168],feed,5)
        self.assertFalse(any(before.values()))

    def test_report_only_when_no_visual_history(self):
        frames,feed = setup([25.,0.,0.])
        frames[150]['observations'] = []
        result,_ = events(frames,feed,5)
        for order in result:
            event, = result[order]
            self.assertFalse(event['transverse_supported'])
            self.assertEqual(event['visual']['status'],'missing_optics')

    def test_silence_splits_windows(self):
        frames,feed = setup([0.,300.,0.],missing=(144,150,156))
        self.assertEqual(len(list(packets(frames,feed,5))),47)
        result,_ = events(frames,feed,5)
        self.assertFalse(any(result.values()))
