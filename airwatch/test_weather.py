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
