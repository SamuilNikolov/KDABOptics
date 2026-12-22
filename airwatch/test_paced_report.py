"""Cross-check replay scoring, paired coverage and failure cases."""
import unittest
from .paced_report import exposure,compare,report


def sample(i=0,label='DA42',angle=0.03,ms=14.):
    return dict(frame=str(i),scene_s=str(i/30),queue_ms='1',grab_ms='2',retrieve_ms='2',
                compute_ms=str(ms),age_ms=str(ms+5),late=str(ms+5>1000/30),prediction=label,
                decision=('correct' if label=='DA42' else 'wrong' if label else 'abstained'),
                track='0',angle_deg=str(angle),status='processed')


def event(i=0,**kw):
    return exposure(sample(i,**kw),i,i/30,'DA42','steady')


class PacedReportTests(unittest.TestCase):
    def test_drops_deadlines_and_recovery(self):
        base = [event(i,label='' if i==1 else 'DA42') for i in range(5)]
        dropped = dict(frame='4',scene_s=str(4/30),queue_ms='0',grab_ms='2',
                       decision='dropped',status='injected')
        last = exposure(dropped,4,4/30,'DA42','periodic')
        candidate = [event(0,ms=36),event(1),event(2,label='DA62'),event(3,label=''),last]
        result = compare(base,candidate)
        self.assertEqual([result[k] for k in ['common','correct','wrong','abstained','late']],[4,2,1,1,1])
        self.assertEqual(result['on_time_per_slot'],.2)
        self.assertEqual(result['on_time_per_processed'],.25)
        self.assertEqual(result['label_changes'],3)
        self.assertEqual(result['gained_correct'],1)
        self.assertEqual(result['lost_correct'],2)
        self.assertEqual(result['dropped_correct'],1)
        for bad in [dict(dropped,track='0'),dict(dropped,status='stale')]:
            with self.assertRaises(ValueError):
                exposure(bad,4,4/30,'DA42','periodic')

    def test_angle_comparison_uses_common_localizations(self):
        missed = dict(sample(1),track='',prediction='',decision='missed',angle_deg='')
        result = compare([event(),event(1,angle=1.)],
                         [event(angle=.02),exposure(missed,1,1/30,'DA42','steady')])
        self.assertEqual(result['common_located'],1)
        self.assertEqual(result['base_deg95'],.03)
        self.assertEqual(result['paired_deg95'],.02)
        self.assertEqual(result['missed'],1)
        self.assertEqual(result['lost_correct'],1)

    def test_reject_corruption(self):
        for change in [dict(late='True'),dict(age_ms='NaN'),dict(angle_deg='-0.01'),dict(track=''),
                       dict(scene_s='1'),dict(compute_ms='11'),dict(prediction='DA62')]:
            with self.assertRaises(ValueError):
                exposure(dict(sample(),**change),0,0.,'DA42','steady')
        with self.assertRaises(ValueError):
            compare([event()],[event(1)])

    def test_pooled_percentiles_and_run_pairing(self):
        params = dict(edge=1280,backend='cpu',threads=1,patterns=['steady'],hashes={'a':'xyz'})
        first = {('DA42','landing',c,'steady'):[event(i,ms=ms) for i in range(540)]
                 for c,ms in [('blue',14),('white',24)]}
        second = {k:[event(i) for i in range(540)] for k in first}
        def compare_runs(hashes):
            return report(dict(A=(params,first),B=(dict(params,edge=1920,hashes=hashes),second)))
        pooled,clips = compare_runs(params['hashes'])
        self.assertEqual(len(pooled),3)
        self.assertEqual(len(clips),6)
        self.assertEqual(pooled[0]['age_ms95'],29.)
        self.assertEqual(pooled[2]['baseline'],'A')
        self.assertEqual(pooled[2]['common'],1080)
        with self.assertRaises(ValueError):
            compare_runs({'a':'tampered'})
