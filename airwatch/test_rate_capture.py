import unittest

from .rate_capture import capture,verify_tracks,WINDOWS
from .test_step_replay import setup


class RateCaptureTests(unittest.TestCase):
    def test_full_denominator_and_decision_time(self):
        frames,feed = setup([0.,0.,0.])
        data = capture(frames,feed,5)
        self.assertEqual(len(data),50*len(WINDOWS))
        for w in WINDOWS:
            self.assertEqual(data[0,w]['status'],'no_link')
            self.assertEqual(data[49,w]['status'],'end_of_recording')
            self.assertEqual(data[25,w]['status'],'estimated')
            self.assertAlmostEqual(data[25,w]['available_s'],5.+w/2)
            self.assertLessEqual(data[25,w]['last_s'],data[25,w]['available_s'])

    def test_whole_fit_audit_cannot_modify_estimates(self):
        frames,feed = setup([0.,0.,0.])
        data = capture(frames,feed,5)
        clip = dict(actor='C172P',optical=frames,targets=[['C172P'] for _ in frames])
        self.assertEqual(verify_tracks(clip,data)[25,1.],'verified')
        clip['targets'][138] = [None]
        self.assertEqual(verify_tracks(clip,data)[25,1.],'unknown')
        self.assertEqual(verify_tracks(clip,data)[25,.4],'verified')
        clip['targets'][162] = ['DA42']
        self.assertEqual(verify_tracks(clip,data)[25,1.],'wrong')
        self.assertEqual(data[25,1.]['status'],'estimated')

    def test_contested_link_and_invalid_position_withhold_pending_estimates(self):
        frames,feed = setup([0.,0.,0.])
        frames[156]['observations'].append(dict(frames[156]['observations'][0],track=2))
        data = capture(frames,feed,5)
        self.assertEqual(data[25,1.]['status'],'link_interrupted')
        self.assertEqual(data[26,1.]['status'],'competing')
        frames,feed = setup([0.,0.,0.])
        feed.points['A'][26] = None
        data = capture(frames,feed,5)
        self.assertEqual(data[25,1.]['status'],'link_interrupted')
        self.assertEqual(data[26,1.]['status'],'invalid_position')
