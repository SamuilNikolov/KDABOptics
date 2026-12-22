"""Independent final selection cannot mix aircraft labels, poses or clocks."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from .motion_vote import select,screen,interior,weather_study,check_weather
from .fallback_timing import check,summarize,replay
from .run import Analyzer
from .shape import PairedShape
from .release import MotionSupport,request_backup,needs_confirmation,geometry_only
from .selective_timing import evaluate


def obs(candidate='DA42',confirmed=True):
    return dict(track=2,candidate=candidate,visual_model=candidate if confirmed else None,
                model=candidate if confirmed else None,type_method='silhouette',
                model_scores={candidate:.91,'C172P':.09},metric={'approx_msl_m':10.} if confirmed else None,
                attitude={'roll':5.} if confirmed else None,ray_enu=[1.,0.,0.],center_px=[60.,50.],
                anchor_px=[61.,50.],width_px=40.,height_px=15.)


class VoteTests(unittest.TestCase):
    def test_only_request_possible_confirmations(self):
        lens = SimpleNamespace(w=120,h=100)
        a = obs(confirmed=False)
        self.assertTrue(needs_confirmation(a,lens))
        for item in (obs(),dict(a,candidate=None),dict(a,center_px=[28.,50.]),
                     dict(a,clutter_check='uncertain_motion')):
            self.assertFalse(needs_confirmation(item,lens))
        with self.assertRaises(ValueError):
            Analyzer({0:lens},demand_fallback=True,selective_fallback=True)
        with self.assertRaises(ValueError):
            Analyzer({0:lens},demand_fallback=True)

    def test_dormant_history_has_no_type_or_pose(self):
        a = dict(obs(),retained=True,rechecked=True,sustained=True,size_range_m=300.)
        b = geometry_only(a)
        self.assertEqual(b['center_px'],a['center_px'])
        self.assertTrue(b['rechecked'])
        self.assertFalse(b['model_scores'])
        for key in ('candidate','model','visual_model','metric','attitude'):
            self.assertIsNone(b[key])
        for key in ('retained','sustained','size_range_m'):
            self.assertNotIn(key,b)
        self.assertEqual(a['model'],'DA42')

    def test_on_demand_uses_fresh_observation_or_keeps_primary(self):
        lens = SimpleNamespace(model=1,spec={'fov':8},w=120,h=100)
        with patch('airwatch.run.Shape') as shape,patch('airwatch.shape.Shape'):
            shape.return_value.crop_mode = 'native'
            shape.return_value.history_s = 6.
            engine = Analyzer({0:lens},sweep='slow_search',pair=('x','y.onnx'),
                              demand_fallback=True,outline_coverage=.5)
        engine.search.planes = object()
        tracks = [SimpleNamespace(ident=i) for i in (2,3)]
        left = [obs(),dict(obs(confirmed=False),track=3)]
        both = [obs(),dict(obs(),track=3)]
        outputs = [both,[],left,[dict(obs(),track=3)],left,[dict(obs('DA62'),track=3)]]
        with patch.object(engine.search,'detect',return_value=[]), \
             patch.object(engine.tracker,'step',return_value=tracks), \
             patch.object(engine.search.sweep,'short_planes'), \
             patch.object(engine,'_describe',side_effect=deepcopy(outputs)) as describe:
            for i in range(3):
                a,b = engine.step({0:np.zeros((100,120),'u1')},i*.1)
                self.assertEqual(a['model'],'DA42')
                self.assertEqual(describe.call_args.args[3],tracks[1:] if i else [])
                self.assertEqual(b['visual_model'],None if i==2 else 'DA42')
                self.assertEqual(bool(b.get('residual_fallback')),i==1)
                if i==1:
                    self.assertEqual(b['outline_coverage'],.5)
        self.assertEqual(engine.backup_samples,2)

    def test_refiner_receives_current_image(self):
        lens = SimpleNamespace(model=1,spec={'fov':8},w=120,h=100)
        with patch('airwatch.run.Refiner') as refiner:
            engine = Analyzer({0:lens},method='jet-hog')
        engine.search.planes = object()
        image = np.zeros((100,120),'u1')
        with patch.object(engine.search,'detect',return_value=[]), \
             patch.object(engine.tracker,'step',return_value=[]):
            engine.step({0:image},.5)
        refiner.return_value.identify.assert_called_once_with(image,.5,[])

    def test_motion_support_only_counts_direct_assessments(self):
        gate = MotionSupport(.5)
        def sample(t,reason=None,checked=False):
            a = dict(obs(),clutter_check=reason,rechecked=checked,sustained=True,residual_fallback=True)
            b = dict(obs(),track=3,clutter_check=None)
            gate.step([a,b],t)
            self.assertEqual(b['motion_support'],1.)
            return a
        sample(0.,'limited_support')
        sample(.1,'uncertain_motion')
        sample(.2,'overlap')
        sample(.3,checked=True)
        a = sample(.4)
        self.assertAlmostEqual(a['motion_support'],1/3)
        self.assertTrue(a['motion_limited'])
        self.assertEqual(a['candidate'],'DA42')
        self.assertEqual(a['ray_enu'],[1.,0.,0.])
        for key in ('model','visual_model','family','attitude','metric'):
            self.assertIsNone(a[key])
        for key in ('residual_fallback','sustained'):
            self.assertNotIn(key,a)
        self.assertEqual(sample(.5)['visual_model'],'DA42')
        sample(.8,checked=True)
        self.assertAlmostEqual(sample(1.1)['motion_support'],.75)
        self.assertEqual(sample(1.6)['motion_support'],1.)

    def test_motion_support_validation(self):
        for v in (float('nan'),0.,1.1):
            with self.assertRaises(ValueError):
                MotionSupport(v)
        with self.assertRaises(ValueError):
            Analyzer({0:object()},motion_support=.5)
        a = dict(obs(),clutter_check=None)
        for records in ([a,a],[dict(a,clutter_check='unknown')],[dict(a,track=None)]):
            with self.assertRaises(ValueError):
                MotionSupport(.5).step(records,.1)
        gate = MotionSupport(.5)
        gate.step([],.1)
        with self.assertRaises(ValueError):
            gate.step([],.1)

    def test_motion_support_follows_final_selection(self):
        lens = SimpleNamespace(model=1,spec={'fov':8},w=120,h=100)
        data = [dict(t=i*.1,frame=i,observations=[
                dict(obs(confirmed=False),clutter_check='uncertain_motion' if i<2 else None)])
                for i in range(4)]
        other = deepcopy(data)
        for i in (2,3):
            other[i]['observations'] = [dict(obs(),clutter_check=None)]
        result = screen(data,other,lens,support=True)
        self.assertEqual(result[2,2]['interior'],('DA42',True))
        self.assertEqual(result[2,2]['interior_50'],(None,False))
        self.assertEqual(result[3,2]['interior_50'],('DA42',True))
        self.assertEqual(result[3,2]['short_50'],(None,False))
        self.assertEqual(other[2]['observations'][0]['model'],'DA42')
        with patch('airwatch.run.Shape') as shape,patch('airwatch.shape.Shape'):
            shape.return_value.crop_mode = 'native'
            shape.return_value.history_s = 6.
            engine = Analyzer({0:lens},sweep='slow_search',pair=('x','y.onnx'),residual_fallback=True,
                              motion_support=.5,clutter_check=True)
        engine.search.planes = object()
        with patch.object(engine.search,'detect',return_value=[]), \
             patch.object(engine.tracker,'step',return_value=[SimpleNamespace(ident=2)]), \
             patch.object(engine.search.sweep,'short_planes'), \
             patch.object(engine,'_classify',side_effect=[x['observations'] for pair in zip(data,other)
                                                          for x in pair]):
            for f in data:
                r, = engine.step({0:np.zeros((100,120),'u1')},f['t'])
                self.assertEqual((r['visual_model'],r['metric'] is not None),result[f['frame'],2]['interior_50'])

    def test_weather_sweep_comparison(self):
        short = dict(sweep='slow_search',method='silhouette',crop_mode='polarity',history_s='6.0',
                     pair_mask='a',pair_head='b',opencv_threads='2',recheck='True',retain='True',
                     sustain='True',clutter_check='True',startup_margin='True')
        long = dict(short,sweep='slow')
        for r in (dict(long,sweep='rank'),dict(long,pair_head='c'),dict(long,min_msl_m='0')):
            with self.assertRaises(ValueError):
                check_weather(short,r)
        clips = {'clip':('WX_Heavy','DA42',1)}
        scene = SimpleNamespace(scene=[0.],lenses={0:SimpleNamespace(w=120,h=100)})
        a = [dict(frame=0,t=0.,observations=[obs(confirmed=False)])]
        b = [dict(frame=0,t=0.,observations=[obs()])]
        def assign(*args,projected):
            projected.update({(0,'DA42'):48.,(0,'DA62'):85.})
            return {},[dict(frame=0,track=2,match='target',reference='DA42',visual=None)]
        prefix = 'airwatch.motion_vote.'
        with patch(prefix+'manifest',side_effect=[(clips,{'clip':r},{}) for r in (short,long)]), \
             patch(prefix+'reference_scene',return_value=(scene,'DA42',{})), \
             patch(prefix+'read',side_effect=[a,b]),patch(prefix+'associate',side_effect=assign):
            totals,_ = weather_study(Path('short'),Path('long'))
        results = {row['policy']:row for row in totals}
        self.assertEqual(results['short']['target_abstained'],1)
        self.assertEqual(results['interior']['target_correct'],1)
        self.assertEqual(results['interior']['secondary_missed'],1)

    def test_selective_eligibility(self):
        lens = SimpleNamespace(w=120,h=100)
        self.assertFalse(request_backup(obs(),lens))
        self.assertTrue(request_backup(obs(confirmed=False),lens))
        self.assertTrue(request_backup(dict(obs(),model_scores={'DA42':.56,'DA62':.44}),lens))
        self.assertFalse(request_backup(dict(obs(confirmed=False),candidate=None),lens))
        self.assertFalse(request_backup(dict(obs(confirmed=False),center_px=[27.,50.]),lens))
        with self.assertRaises(ValueError):
            Analyzer({0:lens},selective_fallback=True,residual_fallback=True)

    def test_selective_runtime(self):
        lens = SimpleNamespace(model=1,spec={'fov':8},w=120,h=100)
        with patch('airwatch.run.Shape') as shape,patch('airwatch.shape.Shape'):
            shape.return_value.crop_mode = 'native'
            shape.return_value.history_s = 6.
            engine = Analyzer({0:lens},sweep='slow_search',pair=('a','b.onnx'),selective_fallback=True)
        tracks = [SimpleNamespace(ident=2),SimpleNamespace(ident=3)]
        left = [obs(),dict(obs(confirmed=False),track=3)]
        right = [obs(confirmed=False),dict(obs(),track=3)]
        engine.search.planes = object()
        with patch.object(engine.search,'detect',return_value=[]), \
             patch.object(engine.tracker,'step',return_value=tracks), \
             patch.object(engine.search.sweep,'short_planes'), \
             patch.object(engine,'_classify',side_effect=[left,right]) as classify:
            result = engine.step({0:np.zeros((100,120),'u1')},.1)
            self.assertEqual(classify.call_args_list[1].args[-1],{3})
            self.assertEqual(engine.backup_samples,1)
            self.assertFalse(result[0].get('residual_fallback'))
            self.assertTrue(result[1]['residual_fallback'])

    def test_selective_audit_rejects_changed_geometry(self):
        a = [dict(frame=0,t=0.,observations=[obs(confirmed=False)])]
        b = [dict(frame=0,t=0.,observations=[obs()])]
        outputs = [[[obs()]],[[obs(confirmed=False)]]]
        rec = SimpleNamespace(path=None,lenses={0:SimpleNamespace(w=120,h=100)})
        links = [dict(track=2,frame=0,match='target',reference='DA42')]
        with patch('airwatch.selective_timing.audit',return_value=({},links)):
            result = evaluate(outputs,a,b,rec)
            self.assertEqual(result['interior']['target_correct'],1)
            self.assertEqual(result['selective']['lost'],1)
            outputs[1][0][0]['width_px'] += 1
            with self.assertRaises(ValueError):
                evaluate(outputs,a,b,rec)

    def test_runtime_shares_detection_only(self):
        lens = SimpleNamespace(model=1,spec={'fov':8},w=120,h=100)
        with patch('airwatch.run.Shape') as shape,patch('airwatch.shape.Shape'):
            shape.return_value.crop_mode = 'native'
            shape.return_value.history_s = 6.
            engine = Analyzer({0:lens},sweep='slow_search',pair=('a','b.onnx'),residual_fallback=True)
        self.assertIsInstance(engine.backup.shape,PairedShape)
        self.assertIs(engine.backup.shape.primary,engine.shape.primary)
        self.assertIs(engine.backup.shape.secondary,engine.shape.secondary)
        self.assertIsNot(engine.backup.shape.tracks,engine.shape.tracks)
        engine.shape.accumulate(3,0.,[np.ones(5)])
        self.assertFalse(engine.backup.shape.tracks)
        engine.search.planes = object()
        with patch.object(engine.search,'detect',return_value=[]) as detect, \
             patch.object(engine.tracker,'step',return_value=[SimpleNamespace(ident=2)]) as track, \
             patch.object(engine.search.sweep,'short_planes') as short, \
             patch.object(engine,'_classify',side_effect=[[obs(confirmed=False)],[obs()]]) as classify:
            result = engine.step({0:np.zeros((100,120),'u1')},.1)
            detect.assert_called_once()
            track.assert_called_once()
            self.assertIs(classify.call_args_list[0].args[2],short.return_value)
            self.assertIs(classify.call_args_list[1].args[2],engine.search.planes)
            self.assertTrue(result[0]['residual_fallback'])
        for kwargs in ({'sweep':'slow_search'},{'pair':('a','b')}):
            with self.assertRaises(ValueError):
                Analyzer({0:lens},residual_fallback=True,**kwargs)

    def test_timing_order_and_crosscheck(self):
        order = []
        rec = SimpleNamespace(scene=[0.,.1,.2],frames=lambda **kw:enumerate(range(3)),crop=lambda f:f)
        def engine(n):
            def step(im,t):
                order.append((n,im[0]))
                return [obs(confirmed=n==1)]
            return SimpleNamespace(step=step)
        outputs,rows = replay(rec,[engine(0),engine(1)],rec.scene)
        self.assertEqual(order,[(0,0),(1,0),(1,1),(0,1),(0,2),(1,2)])
        cases = {(i,2):{'short':(None,False),'interior':('DA42',True)} for i in range(3)}
        check(outputs,cases)
        a,b = summarize(rows,outputs,warmup=1)
        self.assertEqual((a['timed'],a['calls'],b['calls']),(2,0,3))
        del cases[0,2]
        with self.assertRaises(ValueError):
            check(outputs,cases)

    def test_interior_only_limits_fallback(self):
        lens = SimpleNamespace(w=120,h=100)
        a,b = obs(confirmed=False),obs()
        self.assertTrue(interior(a,b,lens)['residual_fallback'])
        b['center_px'] = [25.,50.]
        self.assertIs(interior(a,b,lens),a)
        self.assertIs(interior(b,b,lens),b)

    def test_complete_observation(self):
        a,b = obs(confirmed=False),obs()
        r = select(a,b)
        self.assertTrue(r['residual_fallback'])
        self.assertEqual(r['visual_model'],'DA42')
        self.assertEqual(r['attitude'],b['attitude'])
        self.assertNotIn('residual_fallback',b)
        self.assertIsNone(select(a,obs('DA62'))['visual_model'])
        self.assertIs(select(b,obs()),b)
        with self.assertRaises(ValueError):
            select(b,dict(a,track=3))

    def test_disagreement_suppresses_dependents(self):
        a,b = obs('DA42'),obs('DA62')
        self.assertIs(select(a,b),a)
        r = select(a,b,True)
        for key in ('visual_model','metric','attitude','family','model'):
            self.assertIsNone(r[key])
        self.assertTrue(r['residual_conflict'])
        self.assertEqual(r['ray_enu'],a['ray_enu'])

    def test_gate_and_clock(self):
        a = [dict(frame=0,t=0.,observations=[obs(confirmed=False)])]
        b = [dict(frame=0,t=0.,observations=[obs()])]
        lens = SimpleNamespace(w=120,h=100)
        original = deepcopy((a,b))
        self.assertEqual(screen(a,b,lens)[0,2]['fallback'],('DA42',True))
        self.assertEqual((a,b),original)
        b[0]['observations'][0]['metric']['approx_msl_m'] = -5.
        self.assertEqual(screen(a,b,lens)[0,2]['fallback'],(None,False))
        b[0]['t'] = 1.
        with self.assertRaises(ValueError):
            screen(a,b,lens)
