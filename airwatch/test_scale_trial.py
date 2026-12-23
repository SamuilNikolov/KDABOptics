import unittest

from flight import Fleet
from .phase_inputs import scenario,displacement
from .phase_replay import block,packets
from .scale_trial import decisions,summarize,trial,METHODS


class ScaleTrialTests(unittest.TestCase):
    def test_reproduction_of_prior_indicators(self):
        cases = ('noisy','side25','up10')
        fleet = Fleet()
        for hz in (1,2,5,10):
            s = scenario(fleet,'DA62','downwind',hz,1,'larger_noise')
            refs = {r['case']:r for r in block(s,hz,-1,cases)}
            rows = list(trial(s,hz,-1,cases))
            self.assertEqual(len(rows),len(cases)*len(METHODS))
            for r in rows:
                self.assertGreaterEqual(r['scale'],1.)
                self.assertLessEqual(r['scale'],4.)
                self.assertTrue(r['calibrated'])
                k = {'nominal':'optical','roughness':'scaled'}.get(r['method'])
                if k:
                    self.assertEqual(r['delay_s'],refs[r['case']][k+'_s'])
                    self.assertEqual(r['early'],refs[r['case']]['early_'+k])
            for m in METHODS:
                self.assertEqual(len({r['scale'] for r in rows if r['method']==m}),1)

    def test_decisions_preserve_previous_evidence(self):
        scene = scenario(Fleet(),'B739','liftoff',5,0,'short_memory')
        data = {}
        for case in ('noisy','side25'):
            delta = displacement(scene,case,1)
            data[case] = list(decisions(packets(scene,delta),5))
            for row in data[case]:
                a = row['active']
                if a['roughness'] or a['residual']:
                    self.assertTrue(a['minimum'])
                if a['minimum']:
                    self.assertTrue(a['nominal'])
        self.assertEqual([r for r in data['noisy'] if r['t']<0.],
                         [r for r in data['side25'] if r['t']<0.])

    def test_early_alarm_needs_new_crossing(self):
        def row(t,active):
            return dict(t=t,active=dict.fromkeys(METHODS,active),scales=dict.fromkeys(METHODS,1.),
                        calibrated=True)
        values = [row(-1.,True),row(0.,True),row(.2,False),row(.4,True)]
        self.assertTrue(all(r['delay_s']==.4 and r['early'] for r in summarize(values)))
        self.assertTrue(all(r['delay_s'] is None for r in summarize(values[:2])))
