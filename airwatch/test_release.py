"""The publication filter cannot relabel, change a bearing, or reuse future evidence."""
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from .release import ReleaseGuard,OutlineCoverage
from .coverage_study import screen as coverage_screen
from .release_study import screen,score
from .run import Analyzer,main


def observation(gap=.22,ident=2):
    return dict(track=ident,candidate='DA62',visual_model='DA62',model='DA62',
                model_scores={'DA62':.5+gap/2,'DA42':.5-gap/2},metric={'range_m':90.},
                size_range_m=95.,attitude={'pitch_deg':2.},retained=True,ray_enu=[0.,1.,0.])


class CoverageTests(unittest.TestCase):
    @staticmethod
    def sample(usable=True,track=1):
        o = dict(observation(ident=track),type_method='silhouette')
        if not usable:
            o.update(candidate=None,visual_model=None,model=None,metric=None)
        return o

    def test_mask_failures_separate_tracks_and_recovery(self):
        gate = OutlineCoverage(.5)
        for i in range(2):
            gate.step([self.sample(False)],i/10)
        a,b = self.sample(),self.sample(track=2)
        gate.step([a,b],.2)
        self.assertEqual(a['outline_coverage'],1/3)
        self.assertTrue(a['outline_limited'])
        self.assertEqual(a['candidate'],'DA62')
        self.assertEqual(a['ray_enu'],[0.,1.,0.])
        for key in ('visual_model','model','metric','attitude'):
            self.assertIsNone(a[key])
        self.assertNotIn('retained',a)
        self.assertEqual(b['visual_model'],'DA62')
        c = self.sample()
        gate.step([c],.3)
        self.assertEqual(c['outline_coverage'],.5)
        self.assertEqual(c['visual_model'],'DA62')

    def test_exact_window_and_gaps(self):
        gate = OutlineCoverage(1.)
        gate.step([self.sample(False)],0.)
        for i in range(1,5):
            o = self.sample()
            gate.step([o],i*.25)
            self.assertEqual(bool(o['visual_model']),i==4)
        gate.step([self.sample(False)],1.1)
        o = self.sample()
        gate.step([o],1.6)
        self.assertEqual(o['outline_coverage'],1.)
        with self.assertRaises(ValueError):
            gate.step([],1.6)

    def test_validation(self):
        for v in (0.,float('nan'),1.01):
            with self.assertRaises(ValueError):
                OutlineCoverage(v)
        with self.assertRaises(ValueError):
            Analyzer({0:None},method='ridge',outline_coverage=.5)
        with self.assertRaises(ValueError):
            OutlineCoverage(.5).step([self.sample(),self.sample()],1.)
        with patch('sys.argv',['airwatch.run','--pid','1','--outline-coverage','.5']),patch('airwatch.run.run') as run:
            main()
            self.assertEqual(run.call_args.args[0].outline_coverage,.5)

    def test_archive_screen(self):
        frames = [dict(t=i*.1,frame=i,observations=[self.sample(i==2)]) for i in range(3)]
        original = deepcopy(frames)
        result = coverage_screen(frames)
        self.assertEqual(frames,original)
        self.assertEqual(result[2,1][None],('DA62',True))
        self.assertEqual(result[2,1][.25],('DA62',True))
        self.assertEqual(result[2,1][.4],(None,False))


class ReleaseTests(unittest.TestCase):
    def test_fraction_uses_time_between_processed_exposures(self):
        # Four observations over one second. Intervening camera frames do
        # not count towards evidence when the aircraft goes undetected.
        for policy,want in [('observed',.3),('half_rate',.6)]:
            gate = ReleaseGuard(policy)
            for t in (0.,.25,.35,.6,.7,.9,1.):
                o = observation(.33)
                gate.step([o] if t in (0.,.35,.7,1.) else [],t)
            self.assertAlmostEqual(o['supported_age_s'],want)
            self.assertIsNone(o['visual_model'])
            after = observation()
            gate.step([after],1.6)
            self.assertEqual(after['supported_age_s'],0.)

    def test_dense_track_no_extra_delay(self):
        for policy in ('observed','half_rate'):
            gate = ReleaseGuard(policy)
            for i in range(21):
                o = observation(.27)
                gate.step([o],i*.1)
                self.assertAlmostEqual(o['supported_age_s'],i*.1)
                self.assertEqual(bool(o['visual_model']),i>=11)

    def test_combined_screen_preserves_raw_data(self):
        frames = []
        for i in range(13):
            o = observation(.31)
            o.update(type_method='silhouette',center_px=[50.,50.],width_px=40.,height_px=10.)
            o['metric']['approx_msl_m'] = 12.
            frames.append(dict(frame=i,t=i/10,observations=[o] if i%4==0 else []))
        before = deepcopy(frames)
        result = coverage_screen(frames,lens=SimpleNamespace(w=100,h=100))
        self.assertEqual(frames,before)
        self.assertEqual(result[12,2]['filters'],('DA62',True))
        self.assertEqual(result[12,2]['half_rate'],(None,False))
        self.assertEqual(result[12,2]['observed'],(None,False))

    def test_drop_type_and_range_only(self):
        o = observation()
        ReleaseGuard('ramp2').step([o],3.)
        self.assertTrue(o['release_withheld'])
        self.assertEqual(o['ray_enu'],[0.,1.,0.])
        for k in ('model','visual_model','attitude','metric','family'):
            self.assertIsNone(o[k])
        self.assertNotIn('size_range_m',o)
        self.assertNotIn('retained',o)
        self.assertEqual(o['candidate'],'DA62')

    def test_only_recent_support_can_bypass_ramp(self):
        gate = ReleaseGuard('recent')
        ramp = ReleaseGuard('ramp3')
        for i in range(7):
            pair = [observation(.12+.02*i),observation(.54-.05*i,3)]
            control = deepcopy(pair)
            gate.step(pair,i/10)
            ramp.step(control,i/10)
        self.assertEqual([o['visual_model'] for o in pair],['DA62',None])
        self.assertEqual([o['visual_model'] for o in control],[None,None])
        after = observation()
        gate.step([after],2.)
        self.assertIsNone(after['visual_model'])

    def test_no_upgrade_and_no_mutation(self):
        frames = [dict(t=i/10,observations=[observation()]) for i in range(33)]
        frames[4]['observations'][0].update(visual_model=None,model=None)
        original = deepcopy(frames)
        results = list(screen(frames))
        self.assertEqual(results[:10],list(screen(frames[:10])))
        self.assertEqual(frames,original)
        self.assertTrue(all(not outcome[2] for outcome in results[4].values()))
        self.assertTrue(all(outcome[2]=='DA62' for outcome in results[-1].values()))
        with self.assertRaises(ValueError):
            list(screen(frames[::-1]))
        with self.assertRaises(ValueError):
            ReleaseGuard('recent').step([observation(),observation()],0.)

    def test_matched_track_and_secondary(self):
        trial = dict(key=('DA42','departure','blue'),settings=({'startup_margin':True,'pair':[1,2],'history':6},),
                     folder=SimpleNamespace(name='trial'),ticks=[dict(found='True',prediction='DA62')],
                     frames=[dict(t=1.,observations=[observation(.8,7),observation()])],
                     links=[dict(frame=0,track=2,match='target',reference='DA42'),
                            dict(frame=0,track=7,match='secondary',reference='DA62')])
        rows = [row for row,_ in score(trial)]
        self.assertEqual(rows[0]['wrong'],1)
        self.assertTrue(all(r['secondary_correct']==1 for r in rows))
        self.assertTrue(all(r['abstained']==1 and not r['wrong'] for r in rows[1:]))

    def test_runtime_flags(self):
        with self.assertRaises(ValueError):
            Analyzer({0:None},release_policy='recent')
        with patch('sys.argv',['airwatch.run','--source','0','--release-policy','ramp3','--startup-margin',
                               '--history','6','--pair','a','b']),patch('airwatch.run.run') as run:
            main()
            self.assertEqual(run.call_args.args[0].release_policy,'ramp3')
