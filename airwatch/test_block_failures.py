import unittest

from .block_failures import outcome,assess,combine
from .test_block_camera import event,silent


class FailureTests(unittest.TestCase):
    def test_first_failure_precedence(self):
        d = silent()
        m,c = 'robust45','side25'
        reason = lambda: outcome(d,c,m)
        self.assertEqual(reason(),'silent')
        d[c]['eligible'] = 0
        self.assertEqual(reason(),'no_peak_window')
        first = dict(event(2.,'level'),error=5.)
        d[c]['methods'][m]['first'] = first
        self.assertEqual(reason(),'accurate')
        first.update(error=5.01)
        self.assertEqual(reason(),'imprecise')
        first.update(time=2.01)
        self.assertEqual(reason(),'late')
        first.update(quality='unknown')
        self.assertEqual(reason(),'unknown')
        d['noisy']['methods'][m]['early'] = True
        self.assertEqual(reason(),'control_active')

    def test_cluster_sensitivity(self):
        clips = list(range(24))
        def trials():
            for i in clips:
                d = silent()
                if i<2:
                    d['side25']['methods']['robust45']['first'] = event()
                for _ in range(12):
                    yield dict(clip=i,profile='quick'),d
        subset = [a for a in assess(trials()) if a['case']=='side25' and a['method']=='robust45']
        reference = [dict(profile='quick',scope='all',case='side25',method='robust45',
                          accurate=24,accurate_gained=24,accurate_lost=0,stations=288)]
        row, = combine(subset,reference,clips)
        self.assertEqual((row['clips_better'],row['clips_no_hits'],row['drop_one_low'],
                          row['drop_one_high']),(2,22,12,24))
        with self.assertRaises(ValueError):
            list(combine(subset+subset[:1],reference,clips))
