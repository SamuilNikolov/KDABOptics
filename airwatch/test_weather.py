"""Small inference and experiment-design regressions. No renders or training."""
import importlib.util
import unittest
import cv2
import numpy as np

from .images import Sweep
from .infer import Network
from .paint_replay import repaint
from .shape import Shape,descriptor
from .track_audit import matches
from .weather_data import TEST,TRAIN,VALIDATION,clips
from .weather_eval import select,temporal
from .weather_trials import plan,arguments


class WeatherTests(unittest.TestCase):
    def test_sensor_queue(self):
        from .sensor_campaign import stages
        q = list(stages('FullHD',1920,'DA62','departure',811,['DetailStep811','DetailNorm811']))
        self.assertEqual([job[1] for job in q],['--check','FullHDStep811','FullHDNorm811',
                                                'FullHDRank811','FullHDCompare811'])
        self.assertEqual(q[1][2:],q[2][2:-1])
        self.assertEqual(q[1][2:],q[3][2:-1])
        self.assertEqual(q[2][-1],'--normalize')
        self.assertEqual(q[3][-1],'--reference-sweep')
        self.assertEqual(q[-1][2:8],['TrafficStep811','DetailStep811','DetailNorm811',
                                      'FullHDStep811','FullHDNorm811','FullHDRank811'])
        for job in q[1:4]:
            self.assertIn('--reference-gates',job)
            self.assertIn('--save',job)

    def test_sensor_pairing(self):
        from .sensor_delta import angle_stats,validate_clock
        a,b = angle_stats([[1.,2.,np.nan,4.],[np.nan,5.,6.,7.]])
        self.assertEqual((a['found'],a['paired'],b['paired']),(3,2,2))
        self.assertEqual((a['paired_deg50'],b['paired_deg50']),(3.,6.))
        self.assertIsNone(next(angle_stats([[np.nan],[1.]]))['paired_deg95'])
        ticks = np.arange(540)/30+100.
        validate_clock(ticks,range(540))
        with self.assertRaises(ValueError):
            validate_clock(ticks,[0]*540)
        ticks[20] += .001
        with self.assertRaises(ValueError):
            validate_clock(ticks,range(540))

    def test_pooled_sensor_percentiles(self):
        from .sensor_delta import pooled,COATS
        groups = []
        for i,coat in enumerate(COATS):
            row = dict(run='A',actor='DA42',phase='departure',coat=coat,
                       correct=1,wrong=0,missed=1,abstained=0,over_30hz_budget=0,
                       timed_frames=2,capture_fps=30-i,infer_ms95=str(i+9))
            groups.append(([row],[[float(i),np.nan]]))
        result, = pooled(groups)
        self.assertEqual(result['paired'],5)
        self.assertEqual(result['paired_deg95'],3.8)
        self.assertEqual(result['worst_infer_ms95'],13.)
        self.assertEqual(result['min_capture_fps'],26)
        with self.assertRaises(ValueError):
            list(pooled(groups[::-1]))

    def test_sustained_answer(self):
        from .decision_timeline import timeline
        labels = ['', 'DA42', 'DA42', 'DA62', 'DA62', 'DA62', 'DA62', 'DA62']
        samples = [(i,i/30,l) for i,l in enumerate(labels)]
        row = timeline(samples,'DA62')
        self.assertEqual(row['first_answer_ms'],33.333)
        self.assertEqual(row['first_correct_ms'],100)
        self.assertEqual(row['first_sustained_ms'],233.333)
        self.assertEqual(row['switches'],1)
        self.assertEqual(row['longest_wrong_frames'],2)
        self.assertEqual(row['unanswered'],1)
        for idx,t in [(8,.25),(7,.5)]:
            changed = samples[:-1]+[(idx,t,'DA62')]
            self.assertIsNone(timeline(changed,'DA62')['first_sustained_ms'])
        for bad in [(7,.25,'DA62'),(8,.2,'DA62'),(8,float('nan'),'DA62'),(8,.3,'other')]:
            with self.assertRaises(ValueError):
                timeline(samples+[bad],'DA62')

    def test_detail_step_tag(self):
        from .material_trials import setup
        args = ('DA62','departure','white')
        lo = setup(*args,stepped=True)
        hi = setup(*args,stepped=True,edge=1536)
        self.assertEqual(hi[0],'CoatStepE1536_DA62_departure_white')
        self.assertNotEqual(hi[0],lo[0])
        self.assertEqual(hi[hi.index('--edge')+1],'1536')
        hi[hi.index('--edge')+1] = '1280'
        self.assertEqual(lo[1:],hi[1:])
        from overnight import parse_trial
        fhd = setup(*args,stepped=True,edge=1920)
        self.assertEqual(fhd[0],'CoatStepE1920_DA62_departure_white')
        self.assertEqual(parse_trial(fhd).edge,1920)
        with self.assertRaises(ValueError):
            parse_trial([s for s in fhd if s!='--compact'])
        with self.assertRaises(ValueError):
            setup(*args,stepped=True,edge=3840)
        with self.assertRaises(ValueError):
            setup(*args,edge=1536)

    def test_detector_input_parity(self):
        from .images import extract,fill_batch
        rng = np.random.default_rng(771)
        buf = np.full((8,2,56,96),9.,'f')
        params = [(0,0,64),(159,93,324),(63.33,18.51,87.45),(79,52,45),
                  (-4,71,96),(99,66,156),(78,19,221)]
        for upper in (1,4,10,11,16,32,256):
            planes = rng.integers(0,upper,(2,94,160),dtype='u1')
            planes[1,20:50,32:44] = 255
            expected = np.asarray([extract(planes,*p) for p in params],dtype='f')
            fill_batch(buf,planes,params)
            np.testing.assert_array_equal(buf[:7],expected)
            self.assertTrue(np.all(buf[7]==9))
        with self.assertRaises(ValueError):
            fill_batch(buf,planes,params*2)

    def test_detector_chunking_and_fallback(self):
        from .images import extract
        from .infer import classify_windows
        rng = np.random.default_rng(417)
        planes = rng.integers(0,256,(2,100,176),dtype='u1')
        net = Network(backend='opencv')
        params = [(4+8*i,50,55.75+i) for i in range(19)]
        for n in (0,1,4,8,9,19):
            xs = params[:n]
            patches = [extract(planes,*p) for p in xs]
            expected = net(patches)
            actual = classify_windows(net,planes,xs)
            self.assertEqual(actual.shape,(n,15))
            np.testing.assert_array_equal(expected,actual)
            np.testing.assert_array_equal(classify_windows(lambda x:x,planes,xs),patches)

    def test_auxiliary_coverage_excludes_reserve_and_overlap(self):
        from .traffic_views import eligible,isolated
        for group in (*VALIDATION,*TEST):
            with self.assertRaises(ValueError):
                next(eligible([group]))
        target = dict(visible=np.array([1,1,1,0],bool),size=np.array([[70,15],[70,15],[40,10],[90,25]]),
                      center=np.zeros((4,2)))
        other = dict(partial=np.ones(4,bool),size=np.full((4,2),60),
                     center=np.array([[40,5],[70,0],[0,200],[0,200]]))
        np.testing.assert_array_equal(isolated(target,[other]),[False,True,False,False])
        np.testing.assert_array_equal(target['visible'],[True,True,True,False])

    def test_clutter_replay_compares_all_outputs(self):
        from copy import deepcopy
        from .clutter_audit import checked
        from .recheck import ClutterCheck
        frames = [dict(t=i/30,frame=i,observations=[dict(track=3,center_px=[20+i,42],
                       width_px=60,height_px=12,visual_model='DA42',model='DA42')]) for i in range(9)]
        expected = deepcopy(frames)
        gate = ClutterCheck()
        for row in expected:
            gate.step(row['observations'],row['t'])
        calls = list(checked(deepcopy(frames),expected))
        self.assertEqual(calls[0],((0,3),'DA42','limited_support'))
        self.assertEqual(calls[-1],((8,3),'DA42','kept'))
        with self.assertRaises(ValueError):
            list(checked(deepcopy(frames),expected[:-1]))
        expected[-1]['observations'][0]['model'] = 'DA62'
        with self.assertRaises(ValueError):
            list(checked(deepcopy(frames),expected))

    def test_motion_check_withholds_clutter(self):
        from .recheck import ClutterCheck
        gate = ClutterCheck()
        def sample(k,x,w):
            return dict(track=k,center_px=[x,120.],width_px=w,height_px=30.,
                        visual_model='DA62',model='DA62',size_range_m=600.,metric={'range_m':600.})
        for i in range(24):
            a,b,c,d = sample(1,200+i,80),sample(2,400+.2*(-1)**i,75),sample(3,550,65+2*i),sample(4,750+i,65)
            d['rechecked'] = True
            gate.step([a,b,c,d],i/30)
        self.assertEqual((a['model'],c['model']),('DA62','DA62'))
        self.assertEqual(b['clutter_check'],'uncertain_motion')
        self.assertEqual(d['clutter_check'],'limited_support')
        self.assertIsNone(b['metric'])
        self.assertNotIn('size_range_m',b)
        self.assertIsNone(d['visual_model'])
        self.assertEqual(b['center_px'],[399.8,120.])
        for i in range(24,32):
            a = sample(1,200+i,80)
            gate.step([a,sample(5,300,200)] if i==24 else [a],i/30)
            self.assertEqual(a['clutter_check'],'overlap' if i<29 else None)
        a = sample(1,300,80)
        gate.step([a],2.)
        self.assertEqual(a['clutter_check'],'limited_support')

    def test_long_history_expires(self):
        from .shape import OutlineHistory
        history = OutlineHistory(6.)
        p = np.array([.1,.9])
        self.assertEqual(history.accumulate(1,0.,[p])[1],1)
        self.assertEqual(history.accumulate(1,4.,[p])[1],2)
        self.assertEqual(history.accumulate(1,6.,[p])[1],2)
        with self.assertRaises(ValueError):
            OutlineHistory(13.)

    def test_confirmation_and_exposure_accounting(self):
        from .recheck import confirm
        from .replay_delta import transition
        from .confirmation_sweep import observations
        counts = {}
        def observation(i,local):
            return dict(track=i,rechecked=local,visual_model='DA42',model='DA42',
                        family='light_twin',metric={'range_m':73},size_range_m=73,attitude={})
        for local in [False,True,True]:
            o = observation(1,local)
            self.assertEqual(confirm(o,counts,2),1)
            self.assertEqual(o['status'],'bearing_only')
            self.assertTrue(all(o[k] is None for k in ('metric','attitude','visual_model','model','family')))
            self.assertNotIn('size_range_m',o)
        self.assertEqual(confirm(observation(2,True),counts,2),0)
        o = observation(1,False)
        self.assertEqual(confirm(o,counts,2),2)
        self.assertEqual(o['visual_model'],'DA42')
        a = {1:'miss',2:'wrong',3:'abstain'}
        b = {1:'right',2:'wrong',3:'right'}
        c = transition(a,b)
        self.assertEqual((sum(c.values()),c['miss_to_right'],c['wrong_to_wrong']),(3,1,1))
        with self.assertRaises(ValueError):
            transition(a,{4:'right'})
        with self.assertRaises(ValueError):
            list(observations([dict(frame=1,t=0.,observations=[o])]))

    def test_recheck_requires_new_pixels_and_independent_history(self):
        from .infer import Box,Track,Tracker
        from .recheck import Rechecked,recover
        from types import SimpleNamespace
        def make_track(i,x):
            tr = Track(i)
            for k in range(4):
                p = np.array([x,80.])
                tr.push(k/30,Box(p,p.copy(),90.,20.,np.full(5,.2),np.zeros(3)))
            return tr
        class Net:
            count = 0
            positive = 0
            def __call__(self,patches):
                self.count += 1
                self.n = len(patches)
                out = np.zeros((self.n,15),'f')
                out[:,0] = 20.
                out[:self.positive,0] = -20.
                return out
        a = make_track(1,120.)
        tracker = Tracker()
        tracker.tracks = [a]
        detector = SimpleNamespace(net=Net(),scale=.5,planes=np.zeros((2,100,256),'u1'))
        self.assertFalse(recover(detector,tracker,[],.1))
        self.assertEqual(detector.net.count,0)
        for n in (0,1):
            detector.net.positive = n
            self.assertFalse(recover(detector,tracker,[],.14))
        detector.net.positive = 8
        self.assertFalse(recover(detector,tracker,[a.history[-1][1]],.14))
        tracker.tracks.append(make_track(2,122.))
        self.assertFalse(recover(detector,tracker,[],.14))
        tracker.tracks = [a,make_track(2,260.),make_track(3,390.)]
        self.assertEqual(len(recover(detector,tracker,[],.14)),2)
        self.assertEqual(detector.net.n,8)
        self.assertIsInstance(a.history[-1][1],Rechecked)
        np.testing.assert_allclose(a.history[-1][1].center,[120.,80.])
        tracker.tracks = [a]
        for t in (.22,.29,.38):
            self.assertEqual(recover(detector,tracker,[],t),[a])
        self.assertFalse(recover(detector,tracker,[],.46))
        self.assertEqual(a.history[-1][0],.38)
        self.assertEqual(tracker.counter,0)

    def test_dashboard_contention(self):
        from unittest.mock import Mock,patch
        from .weather_campaign import publish
        src = Mock()
        with patch('airwatch.weather_campaign.time.sleep') as wait:
            src.replace.side_effect = [PermissionError(),PermissionError(),None]
            publish(src,'status.json')
            self.assertEqual(wait.call_count,2)
            src.replace.side_effect = FileNotFoundError()
            with self.assertRaises(FileNotFoundError):
                publish(src,'status.json')
            src.replace.side_effect = PermissionError()
            with self.assertRaises(PermissionError):
                publish(src,'status.json')
            self.assertEqual(wait.call_count,10)

    @unittest.skipUnless(importlib.util.find_spec('torch'),'training dependencies optional')
    def test_grouped_loss_ignores_missing_masks(self):
        import torch
        from .shape_train import hardest_views
        # A full repaint group, a single valid silhouette, then a lost group.
        x = torch.arange(24,dtype=torch.float32,requires_grad=True)
        keep = torch.arange(24)<9
        loss = hardest_views(x,keep)
        self.assertAlmostEqual(float(loss.detach()),((7+6)/2+8)/2)
        loss.backward()
        expected = torch.zeros_like(x)
        expected[6:9] = torch.tensor([.25,.25,.5])
        torch.testing.assert_close(x.grad,expected)
        self.assertEqual(float(hardest_views(x.detach(),~torch.ones_like(keep))),0.)

    def test_matrix_parity_keys(self):
        from .material_parity import unique
        self.assertEqual(unique([(10,''),(11,'DA42')]),{10:'',11:'DA42'})
        with self.assertRaises(ValueError):
            unique([(1,''),(1,'DA62')])
        with self.assertRaises(ValueError):
            unique([])

    def test_stepped_grid_retains_serialized_boundary(self):
        from .material_cadence import common_grid
        times = np.round(470.367292666+np.arange(540)/30,8)
        stamps = times-times[0]
        g,idx,observed,n = common_grid([stamps]*5,30,.002)
        self.assertEqual((n,len(g)),(540,540))
        self.assertEqual(idx.shape,(5,540))
        self.assertAlmostEqual(np.ptp(observed,axis=0).max(),0.)

    def test_matrix_classifier_matches_live(self):
        from types import SimpleNamespace
        from .material_matrix import predict
        from .geometry import accept_outline
        from .recordings import MODELS
        grid = np.arange(10)/30
        rng = np.random.default_rng(613)
        raw = rng.integers(100,110,(10,2,56,96),dtype='u1')
        raw[:,1] -= 100
        raw[:,0,20:34,16:80] = 180
        raw[:,1,20:34,16:80] = 85
        rows = np.array([[i,2,i+3,64.,47.5,27.5,1] for i in range(10)])
        for mode in ('native','polarity'):
            single = Shape(crop_mode=mode)
            other = Shape(crop_mode=mode)
            expected = []
            box = SimpleNamespace(center=np.array([47.5,27.5]),width=64.)
            for i,t in enumerate(grid):
                track = SimpleNamespace(ident=2,history=[(t,box)]*(i+3))
                r = single.step(raw[i],t,track)
                expected.append(MODELS[int(np.argmax(r[0]))] if accept_outline(r,i+3,64) else '')
            key = 'segment','head',mode
            for _ in range(2):
                result = predict(rows,raw,grid,{key:other})[key]
                self.assertEqual(result.tolist(),expected)
            self.assertFalse(accept_outline((np.array([.8,.2]),3),5,64))
            self.assertTrue(accept_outline((np.array([.8,.2]),4),5,64))

    def test_matrix_association_excludes_clutter(self):
        from .material_matrix import grade
        rows = np.array([[0,2,5,64,100,130,1],[0,3,5,64,100,101,1],[1,2,5,64,100,100,0]])
        truth = dict(center=np.full((2,2),100.),size=np.full((2,2),100.),visible=np.ones(2,bool))
        mask,found,y = grade(rows,{'a':np.array(['DA62','DA42','DA42'])},truth,np.arange(2))
        self.assertEqual(found.tolist(),[True,False])
        self.assertEqual(y['a'].tolist(),['DA42',''])

    def test_material_screen_accounting(self):
        from .material_report import combine,FLIGHTS,COATS
        from .material_matrix import summarize
        key = 'mask','head','native'
        flights = {}
        for actor,phase in FLIGHTS:
            def example(coat):
                other = 'DA42' if actor=='DA62' else 'DA62'
                labels = [actor,actor if coat!='red' else other,'','']
                return np.ones(4,bool),np.array([True,True,True,False]),{key:np.array(labels)}
            runs = {c:example(c) for c in COATS}
            totals,details,_ = summarize(actor,phase,np.arange(4),runs,[key],'rank')
            flights[actor,phase] = totals[0],{r['coat']:r for r in details}
        out = combine(flights)
        self.assertEqual([out[k] for k in ('exposures','missed','abstained','correct','wrong')],
                         [80,20,20,36,4])
        self.assertEqual((out['repeat_switches'],out['variants_switches'],out['all_correct']),(0,4,4))
        one = flights.pop(('DA42','landing'))
        with self.assertRaises(ValueError):
            combine(flights)
        del one[1]['repeat']
        flights['DA42','landing'] = one
        with self.assertRaises(ValueError):
            combine(flights)

    def test_material_pool_votes(self):
        from .material_pool import blend,replay
        from .recordings import MODELS
        from types import SimpleNamespace
        a,b = np.eye(len(MODELS),dtype='f')[:2]
        np.testing.assert_allclose(blend(a,b,.25),a*.75+b*.25)
        self.assertIsNone(blend(None,b,0.))
        self.assertIsNone(blend(a,None,1.))
        self.assertIsNone(blend(None,None,.5))
        self.assertIs(blend(None,b,.25),b)
        self.assertIs(blend(a,None,.75),a)
        models = [SimpleNamespace(predict=lambda g,d,p=p:(None,p)) for p in (a,b)]
        rows = np.array([[i,2,5+i,64.,0.,0.,1] for i in range(6)])
        rows[4,1] = 3
        y = replay(rows,[(None,None)]*6,np.arange(6)/30,models)
        # The fourth tick can be answered. A new track cannot inherit past votes.
        self.assertEqual(y[.25,1.2,'pool'].tolist(),['','','',MODELS[0],'',MODELS[0]])
        self.assertEqual(y[.75,1.2,'pool'].tolist(),['','','',MODELS[1],'',MODELS[1]])
        self.assertFalse(np.any(y[.5,1.2,'pool']!=''))

    def test_bounded_gaps(self):
        from .material_gaps import gaps
        y = [False,True]+[False]*9+[True]+[False]*10+[True,False,False]
        r = gaps(y,np.arange(len(y))/30,30)
        self.assertEqual((r['startup'],r['end'],r['bounded'],r['within_track']),(1,2,19,9))
        self.assertEqual(gaps([False]*3,[0,.1,.2],10)['end'],0)
        with self.assertRaises(ValueError):
            gaps([True,False,True],[0,.1,.3],10)

    def test_paired_crops_match_live(self):
        from types import SimpleNamespace
        from .shape import BUNDLE,PairedShape
        from .material_pool import replay
        from .geometry import accept_outline
        from .recordings import MODELS
        from .refine import patch
        pair = PairedShape(Shape(crop_mode='polarity'),BUNDLE/'mask.onnx',BUNDLE/'outline.onnx')
        with self.assertRaises(ValueError):
            PairedShape(Shape(crop_mode='cycle'),BUNDLE/'mask.onnx',BUNDLE/'outline.onnx')
        box = SimpleNamespace(center=np.array([66.5,39.5]),width=70.)
        times = np.arange(18)/30
        samples,rows,live = [],[],[]
        for i,t in enumerate(times):
            raw = np.zeros((2,80,132),'u1')
            raw[:,34:46,35:99] = 110+i
            raw[:,27:34,85:94] = 140
            tr = SimpleNamespace(ident=2,history=[(t,box)]*(i+3))
            samples.append([patch(p,*box.center,box.width) for p in raw])
            rows.append([i,2,i+3,box.width,*box.center,1])
            r = pair.step(raw,t,tr)
            live.append(MODELS[np.argmax(r[0])] if accept_outline(r,i+3,box.width) else '')
        self.assertGreater(len(pair.tracks[2]),3)
        self.assertLessEqual(len(pair.tracks[2]),len(times))
        y = replay(rows,samples,times,[Shape(crop_mode='polarity'),Shape()])
        self.assertEqual(live,y[.5,1.2,'pool'].tolist())

    def test_material_stability(self):
        from .material_cadence import stability,audit_ticks,COATS
        ok,bad = 'DA62','DA42'
        y = {k:[ok,ok,ok,bad,''] for k in COATS}
        y['red'][1] = ''
        y['blue'][2] = bad
        m = stability(ok,'landing',y)
        self.assertEqual((m['visible'],m['all_answered'],m['all_correct'],m['mixed_labels'],
                          m['stable_wrong'],m['both_controls_correct']),(5,3,1,1,1,3))
        self.assertEqual(m['variant_error_after_controls'],1)
        self.assertEqual(m['variant_missing_only_after_controls'],1)
        rows = [dict(actor=ok,phase='landing',coat=k,tick=i,prediction=v)
                for k,preds in y.items() for i,v in enumerate(preds)]
        self.assertEqual(audit_ticks(reversed(rows)),[m])
        for invalid in (rows[:-1],rows+rows[:1]):
            with self.assertRaises(ValueError):
                audit_ticks(invalid)

    def test_polarity_ensemble(self):
        model = Shape(crop_mode='polarity')
        rng = np.random.default_rng(118)
        for amplitude in (3,21,116):
            g = rng.integers(127-amplitude,127+amplitude,(56,96),dtype='u1')
            d = rng.integers(0,7,(56,96),dtype='u1')
            d[19:36,20:77] += 67
            a = model.segment(g,d)
            b = model.segment(255-g,d)
            np.testing.assert_array_equal(a,b)
            self.assertTrue(a.any())

    def test_common_time_quality(self):
        from .material_cadence import quality
        from .material_trials import setup
        x = np.arange(180)/10
        self.assertTrue(quality(x,180,10))
        self.assertFalse(quality(np.delete(x,[54,55,56]),180,10))
        self.assertFalse(quality(x[:90],90,10))
        self.assertFalse(quality(x[::2],180,10))
        a,b = [setup('DA62','landing','stock',n) for n in (1,2)]
        self.assertNotEqual(a[0],b[0])
        self.assertEqual(a[1:],b[1:])
        with self.assertRaises(ValueError):
            setup('DA62','landing','stock',0)

    def test_common_time_grid(self):
        from .material_cadence import common_grid
        # Opposite nearest samples straddle 0.1s. A later pair is much closer.
        left = np.array([0,.079,.133,.133,.2,.3,.4])
        right = np.array([0,.125,.210,.4])
        ticks,idx,t,n = common_grid([left,right])
        self.assertEqual(n,5)
        np.testing.assert_allclose(ticks,[0,.1,.2,.4])
        self.assertEqual(idx[0].tolist(),[0,2,4,6])
        self.assertTrue((np.diff(t,axis=1)>0).all())
        self.assertLessEqual(float(np.max(np.ptp(t,axis=0))),.04)
        for a,b in [([0,.2],[1,2]),([.1,0],[0,.1]),([np.nan],[0])]:
            with self.assertRaises(ValueError):
                common_grid([a,b])
        with self.assertRaises(ValueError):
            common_grid([left,right],hz=20,skew=.027)

    def test_material_alignment(self):
        from .material_eval import align,compare
        a = np.arange(5)*.04
        b = np.array([.005,.01,.044,.081,.13,.21])
        i,j = align(a,b)
        self.assertEqual(i.tolist(),[0,1,2,3])
        self.assertEqual(j.tolist(),[0,2,3,4])
        with self.assertRaises(ValueError):
            align(a,[.01,.01])
        stats = compare((a,np.array(['DA42','','DA62','DA42','DA42']),np.ones(5,bool)),
                        (b,np.array(['DA42','DA42','DA42','DA42','','']),np.ones(6,bool)),'DA42')
        self.assertEqual((stats['matched'],stats['paired'],stats['switches'],stats['acceptance_changes']),
                         (4,2,1,2))

    def test_material_controls(self):
        from .material_trials import setup
        from overnight import flags,parse_trial
        a,b = [setup('DA62','landing',k) for k in ('stock','repeat')]
        self.assertEqual(a[1:],b[1:])
        stepped = setup('DA62','landing','stock',stepped=True)
        self.assertNotEqual(stepped[0],a[0])
        controls = flags(parse_trial(stepped))
        self.assertIn('-OpticsStepHz=30',controls)
        self.assertIn('-OpticsMatchNoise',controls)
        self.assertNotIn('-OpticsStepHz=30',flags(parse_trial(a)))
        for color in ('red','white','blue'):
            c = setup('DA62','landing',color)
            self.assertEqual(a[1:],c[1:-2])
            self.assertIn('-OpticsDiamondPaint='+color,flags(parse_trial(c)))
            with self.assertRaises(ValueError):
                parse_trial([x for x in c if x!='--offline'])
        with self.assertRaises(ValueError):
            setup('DA42','departure','unrecognized')

    def test_split_preserves_motion(self):
        rng = np.random.default_rng(62)
        channels = [Sweep(k) for k in ('basic','timed','rank','split')]
        for i in range(15):
            img = rng.integers(0,256,(56,96),'u1')
            raw,filtered,rank,split = [s.update(img,i/30) for s in channels]
        self.assertFalse(np.array_equal(raw[1],filtered[1]))
        for motion,s in zip([rank,split],channels[2:]):
            np.testing.assert_array_equal(motion[1],filtered[1])
            np.testing.assert_array_equal(s.raw[1],raw[1])
            self.assertIsNone(s.update(img,2))
            self.assertIsNone(s.raw)

    def test_follow_dependencies(self):
        from .weather_follow import tasks
        done = {'Edge811_segment','Twin811_outline','Robust812_detector'}
        self.assertEqual([name for name,_ in tasks(done)],['LiveRateDetect812','PaintCheckDetect812'])
        done.add('Robust811_detector')
        jobs = dict(tasks(done))
        self.assertEqual(len(jobs),6)
        self.assertIn('LiveRateTwin811',jobs)
        self.assertIn('PaintCheckTwin811',jobs)
        for key,cmd in jobs.items():
            self.assertEqual(cmd[cmd.index('--groups')+1],'WX_Heavy')
            self.assertEqual(cmd[cmd.index('--stride')+1],'1' if key.startswith('LiveRate') else '3')
            self.assertFalse(any('Reserve' in s for s in cmd))

    def test_handoff_gaps(self):
        from .weather_follow import transitions
        stages = ['starting','running','complete','running','complete','awaiting capture',
                  'running','interrupted','starting','running']
        def record(second,stage):
            return dict(t=f'2026-12-22T12:00:{second:02}+00:00',stage=stage)
        gaps,waits,restarts = transitions(record(t,s) for t,s in zip([0,1,5,6,11,12,22,40,49,50],stages))
        self.assertEqual((gaps,waits,restarts),([1.],[10.],[9.]))

    def test_contrast_change_cannot_freeze_segmenter(self):
        rng = np.random.default_rng(317)
        dark = np.full((56,96),64,'u1')
        bright = rng.integers(0,256,dark.shape,dtype='u1')
        box = dark.copy()
        box[20:35,14:76]=180
        model = Shape()
        baseline = model.segment(dark,dark*0)
        expected = Shape().segment(box,box-dark)
        self.assertFalse(np.array_equal(expected,baseline))
        for frame in [bright,box,dark,bright,box]:
            residual = cv2.absdiff(frame,dark)
            np.testing.assert_array_equal(model.segment(frame,residual),
                                          Shape().segment(frame,residual))

    def test_weather_matching(self):
        modes = list(plan())
        self.assertEqual(len(set(modes)),12)
        a,b = [arguments(name,'landing','test') for name in ('Dry','Rain')]
        self.assertEqual([i for i,(x,y) in enumerate(zip(a,b)) if x!=y],[a.index('--rain')+1])
        self.assertIn('--offline',a)
        self.assertFalse(set(TRAIN)&set(VALIDATION))
        self.assertFalse((set(TRAIN)|set(VALIDATION))&set(TEST))
        for group in TEST:
            with self.assertRaises(ValueError):
                clips(group,'departure')

    def test_timed_motion(self):
        # One-frame transient and a sustained object. The last support must be
        # ~100 ms old even if the camera publishes at 30 fps.
        def signal(rate):
            sweep = Sweep('timed')
            for i in range(rate+1):
                frame = np.zeros((48,144),'u1')
                if i>=rate-rate//10:
                    frame[10:20,15:30]=100
                if i>=rate-1:
                    frame[30:36,80:90]=100
                result = sweep.update(frame,i/rate)
            return result[1]
        a,b = signal(10),signal(30)
        self.assertGreater(b[15,20],b[32,84]*3)
        self.assertEqual(a[15,20],b[15,20])
        s = Sweep('persistent')
        blank = np.zeros_like(a)
        self.assertIsNone(s.update(blank,0))
        self.assertIsNone(s.update(blank,2))

    def test_repaint_is_local(self):
        g = np.full((56,96),180,'u1')
        coverage = np.zeros((2,56,96),'u1')
        coverage[0,15:40,20:70]=255
        coverage[1,18:25,43:53]=255
        x = repaint(g,coverage,(47.5,27.5),64,'red')
        self.assertTrue(np.all(g==180))
        self.assertTrue(np.all(x[coverage[1]==0]==180))
        self.assertTrue(np.all(x[coverage[1]!=0]<120))
        self.assertFalse(np.shares_memory(g,x))

    def test_crop_phase(self):
        s = Shape(crop_mode='cycle')
        self.assertEqual([s.phase(t) for t in (1.,1.,2.,3.,4.)],[1,1,2,0,1])
        with self.assertRaises(ValueError):
            Shape(history_s=0.)
        with self.assertRaises(ValueError):
            Shape(crop_mode='always')

    def test_association(self):
        links = matches(np.array([[.01,.08],[.04,.86],[.43,.46]]))
        self.assertEqual(links,{0:1,1:0})
        self.assertEqual(matches(np.ones((3,0))),{})
        links = matches(np.array([[.1],[.02]]))
        self.assertEqual(links,{1:0})

    def test_causal_aggregation(self):
        p = np.tile([0.,.8,.2,0.,0.],(10,1))
        data = dict(t=np.arange(10)*.15,clip=['a']*5+['b']*5)
        y = select(temporal(p,data,1.2),.39,.18)
        self.assertEqual(y.tolist(),[-1,-1,-1,1,1,-1,-1,-1,1,1])
        p[9]=0
        z = select(temporal(p,data,1.2),.39,.18)
        self.assertTrue(np.array_equal(y[:9],z[:9]))
        self.assertEqual(z[9],-1)

    @unittest.skipUnless(importlib.util.find_spec('torch'),'training dependencies optional')
    def test_class_blind_detector(self):
        import torch
        from .weather_train import Proposal
        x = torch.zeros((8,2,56,96))
        net = Proposal().eval()
        with torch.inference_mode():
            y = net(x)
        self.assertEqual(tuple(y.shape),(8,15))
        np.testing.assert_array_equal(y[:,1:6].numpy(),np.repeat(y[:,1:2].numpy(),5,axis=1))


if __name__=='__main__':
    unittest.main()
