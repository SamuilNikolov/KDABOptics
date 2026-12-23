import unittest

from .pose_trial import observe,score,links
from .test_step_replay import setup


class PoseTrialTests(unittest.TestCase):
    def setUp(self):
        frames,feed = setup([0.,0.,0.])
        for f in frames:
            f['observations'][0]['attitude'] = dict(heading_deg=358.)
        self.t = feed.stamps['A']
        self.pairs = list(links(frames,feed))
        self.angles = [dict(heading_deg=8. if t>=5. else 358.) for t in self.t]

    def results(self,labels,first=25):
        data = list(observe(self.t,self.pairs,self.angles,'heading_deg'))
        rows = score(data,labels,first,5.,10.,10.,'heading_deg')
        return {r['method']:r for r in rows if r['threshold']==5.}

    def test_step_and_level(self):
        r = self.results([True]*50)
        for v in r.values():
            self.assertEqual(v['estimate'],10.)
            self.assertTrue(v['verified'] and v['aligned'])
            self.assertAlmostEqual(v['alert_s'],.4)
            self.assertEqual(v['first_error'],0.)
        self.assertEqual(r['level']['eligible'],21)
        self.assertEqual(r['change']['eligible'],1)

    def test_earlier_label_excludes_only_change(self):
        labels = [True]*50
        labels[17] = False
        r = self.results(labels)
        self.assertTrue(r['level']['verified'])
        self.assertFalse(r['change']['verified'])
        self.assertFalse(r['change']['eligible'])
        self.assertIsNone(r['change']['first_error'])
        self.assertIsNotNone(r['change']['alert_s'])

    def test_disconnected_history(self):
        self.pairs[24] = (4.8,None)
        r = self.results([True]*50)
        self.assertIsNone(r['change']['alert_s'])
        self.assertFalse(r['change']['eligible'])
        self.assertAlmostEqual(r['level']['alert_s'],.8)

    def test_delayed_change_without_baseline(self):
        self.angles = [dict(heading_deg=8. if t>=8. else 358.) for t in self.t]
        r = self.results([True]*50)
        self.assertTrue(r['change']['verified'])
        self.assertFalse(r['change']['aligned'])
        self.assertIsNone(r['change']['first_error'])
        self.assertEqual(r['change']['estimate'],0.)
