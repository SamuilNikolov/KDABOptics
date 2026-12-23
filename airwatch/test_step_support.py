import unittest

from .step_support import reasons
from .test_step_replay import setup


class SupportAuditTests(unittest.TestCase):
    def test_cause_is_local_to_fitted_window(self):
        frames,feed = setup([25.,0.,0.])
        times = feed.stamps['A']
        self.assertEqual(reasons(frames,feed,times,19,28),'complete')
        self.assertEqual(reasons(frames[:145],feed,times,19,28),'incomplete')
        frames[150]['observations'].append(dict(frames[150]['observations'][0],track=2))
        self.assertEqual(reasons(frames,feed,times,19,28),'competing')
        self.assertEqual(reasons(frames,feed,times,19,25),'complete')
        frames[138]['observations'] = []
        self.assertEqual(reasons(frames,feed,times,19,28),'absent+competing')
