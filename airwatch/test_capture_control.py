"""No renderer or recordings needed for the controlled sensor comparison tests."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from .capture_control import schedule,conditions,timing,compare,paired_pose,verify_source,input_hashes,score
from .source_delta import decision,contrast,load,rows
from .uhd_trial import plan
from .detail_budget import budget
from .capture_control import common_errors
from .transport_probe import runs,summarize
from .uhd_replay import MODES,summarize as replay_summary
from .run import Analyzer


class CaptureControlTests(unittest.TestCase):
    def test_same_three_sensor_subset(self):
        def item(i):
            return dict(frame=i,found=True,angle=.001*i,visual_correct=True,correct=True,range_pct=i)
        clips = {w:[item(i) for i in range(4)] for w in (1280,1920,3840)}
        clips[1280][0] = dict(frame=0,found=False)
        clips[1920][1]['visual_correct'] = False
        clips[3840][2]['correct'] = False
        rows = list(common_errors(clips))
        self.assertEqual(len(rows),12)
        for row in rows:
            expected = {'angle_deg':(3,.002),'range_pct':(1,3)}.get(row['measure'],(0,None))
            self.assertEqual((row['common'],row['median']),expected)
        clips[1920][0]['frame'] = 1
        with self.assertRaises(ValueError):
            list(common_errors(clips))

    def test_half_detail_keeps_native_lens(self):
        lens = SimpleNamespace(w=3840,h=2160,model=1,spec={'fov':8})
        engine = Analyzer({0:lens},method='cnn',sweep='rank',half_detail=True,reference_gates=True)
        self.assertEqual(engine.search.scale,.5)
        self.assertEqual(engine.gate_scale,1/3)
        self.assertIs(engine.lens,lens)
        for opts in [dict(normalize=True),dict(reference_sweep=True)]:
            with self.assertRaises(ValueError):
                Analyzer({0:lens},method='cnn',half_detail=True,**opts)
        with self.assertRaises(ValueError):
            Analyzer({0:lens,1:lens},half_detail=True)
        lens.w = 1920
        with self.assertRaises(ValueError):
            Analyzer({0:lens},half_detail=True)

    def test_four_way_angle_support(self):
        series,reports = {},{}
        for j,mode in enumerate(MODES):
            series[mode] = [dict(frame=i,found=True,angle=i*.01) if i!=j
                            else dict(frame=i,found=False) for i in range(5)]
            reports[mode] = dict(timed_frames=5,found=4,visual_correct=0,ms50=10,ms95=12,over_30hz_budget=0)
        scores = list(replay_summary(series,reports))
        self.assertEqual(len(scores),4)
        for s in scores:
            self.assertEqual((s['paired'],s['paired_deg95'],s['missed'],s['abstained']),(1,.04,1,4))
        reports['native']['found'] = 5
        with self.assertRaises(ValueError):
            list(replay_summary(series,reports))

    def test_no_encoder_probe(self):
        from overnight import parse_trial,flags
        [(width,command)] = list(runs(2,'DA42',window=True))
        self.assertEqual(width,3840)
        self.assertIn('-OpticsWindowUHD',flags(parse_trial(command)))
        [(width,fast)] = list(runs(2,'DA42',window=True,single_ray=True))
        self.assertEqual(parse_trial(fast).grid,1)
        self.assertEqual(parse_trial(command).grid,2)
        self.assertNotEqual(fast[0],command[0])
        self.assertEqual([i for i,(x,y) in enumerate(zip(command,fast,strict=True)) if x!=y],
                         [0,command.index('--grid')+1])
        with self.assertRaises(ValueError):
            list(runs(2,'DA42',single_ray=True))
        for key in ('--window-uhd','--transport-only'):
            with self.assertRaises(ValueError):
                parse_trial([arg for arg in fast if arg!=key])
        items = list(runs(2,'DA42'))
        self.assertNotIn('-OpticsWindowUHD',flags(parse_trial(items[-1][1])))
        with self.assertRaises(ValueError):
            parse_trial(items[0][1]+['--window-uhd'])
        self.assertEqual([e for e,_ in items],[1280,1920,3840])
        for edge,args in items:
            parsed = parse_trial(args)
            self.assertTrue(parsed.transport_only)
            self.assertTrue(parsed.offline)
            self.assertEqual(parsed.cap,30)
            self.assertEqual(parsed.edge,edge)
            self.assertTrue(args[0].endswith('_Transport'))
        with self.assertRaises(ValueError):
            parse_trial([v for v in items[0][1] if v!='--diamond-step'])

    def test_transport_loss(self):
        ids = np.arange(541)
        t = ids/30
        ticks = np.stack([t,t+.03,t+.041,t+100,ids,ids+200],axis=1)
        stats = dict(n=541,first_eye_only=True,p95_age_ms=41,skipped=0,gpu_skips=0,
                     wall_speed=1.,delivery_fps=30.,render_ticks_hz=30.)
        ref = t[:-1]+100
        self.assertTrue(summarize(dict(stats=stats),ticks,ref)['continuous'])
        subset = np.delete(ticks,100,axis=0)
        info = dict(stats=dict(stats,n=540,skipped=1,delivery_fps=539/18))
        row = summarize(info,subset,ref)
        self.assertFalse(row['continuous'])
        self.assertEqual(row['missing'],1)
        for column in (0,2,3,4,5):
            bad = subset.copy()
            bad[100,column] += .0001
            if column in (0,2):
                bad[100,column] += .1
            with self.assertRaises(ValueError):
                summarize(info,bad,ref)

    def test_bounded_single_uhd_plan(self):
        from overnight import flags,parse_trial
        tags = set()
        for cap in (10,15,30):
            trials = list(plan(2,cap,True))
            self.assertEqual(len(trials),4)
            for actor,phase,take,base,args in trials:
                ctrl,uhd = parse_trial(base),parse_trial(args)
                self.assertEqual(uhd.edge,3840)
                self.assertEqual(uhd.cube,1120)
                self.assertEqual(uhd.cap,cap)
                self.assertEqual(uhd.active,1)
                self.assertEqual(set(flags(uhd))-set(flags(ctrl)),{'-OpticsSingleUHD'})
                self.assertIn('-OpticsStepHz=30',flags(uhd))
                tags.add(args[0])
        self.assertEqual(len(tags),12)
        self.assertEqual(len(list(plan(2,30))),2)
        for flag in ('--diamond-step','--compact','--dense','--fleet-aa','--ordered',
                     '--parallel-film','--prime','--offline','--detail'):
            with self.assertRaises(ValueError,msg=flag):
                parse_trial([s for s in args if s!=flag])
        for flag,val in (('--active','2'),('--cube','1024'),('--cap','25'),('--edge','3839')):
            bad = args.copy()
            bad[bad.index(flag)+1] = val
            with self.assertRaises(ValueError,msg=flag):
                parse_trial(bad)
        with self.assertRaises(ValueError):
            parse_trial(args+['--plates','2'])
        bad = base.copy()
        bad[bad.index('--cap')+1] = '10'
        with self.assertRaises(ValueError):
            parse_trial(bad)

    def test_uhd_requires_native_source(self):
        lens = dict(direct=True,cached_detail=True,moving_samples_across=4480)
        info = dict(edge=3840,cube=1120,fleet_cube=1120,lenses=dict(cam0=lens))
        verify_source(info,1120)
        lens['moving_samples_across'] = 2240
        with self.assertRaises(ValueError):
            verify_source(info,1120)

    def test_control_roundtrip(self):
        def capture(args,edge):
            actor = args[args.index('--runway-actor')+1]
            cube = int(args[args.index('--cube')+1])
            return (SimpleNamespace(path=tmp,actor=actor,scene=np.arange(540)/30),
                    dict(cube=cube,fleet_cube=cube),dict(delivery_fps=30,age_ms95=45))
        def labels(rec):
            return dict(state=np.zeros((540,6)),model=rec.actor,visible=np.ones(540,bool))
        events = [dict(frame=i,found=False,correct=False) for i in range(540)]
        events[2].update(found=True,visual_identified=True,visual_correct=False,angle=.02,candidate='C172P')
        result = dict(ms95=12,over_30hz_budget=0),events
        with TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            for model,files in [('Robust811',['detail']),('Edge811',['mask']),('TrafficMix811',['outline']),
                                ('Standard811',['mask','outline'])]:
                (tmp/model).mkdir()
                for file in files:
                    (tmp/model/(file+'.onnx')).write_bytes(b'test')
            for name in ('Live.mp4','film.json','trial.json','timestamps.csv'):
                (tmp/name).write_bytes(b'sample')
            with (patch('airwatch.capture_control.ROOT',tmp),patch('airwatch.capture_control.Network'),
                  patch('airwatch.capture_control.cv2.setNumThreads'),patch('airwatch.capture_control.check',capture),
                  patch('airwatch.capture_control.camera',return_value=np.zeros(3)),
                  patch('airwatch.capture_control.evaluation_labels',labels),
                  patch('airwatch.capture_control.assess',return_value=result),
                  patch('airwatch.source_delta.check',capture),
                  patch('airwatch.source_delta.camera',return_value=np.zeros(3)),patch('builtins.print')):
                score('base',2)
                score('other',2,1120)
                pairs = [contrast(a,b) for a,b in zip(load(tmp/'base',2,1024),load(tmp/'other',2,1120),strict=True)]
                self.assertEqual(len(pairs),8)
                self.assertEqual(pairs[0][0]['base_wrong'],1)
                self.assertEqual(pairs[0][0]['other_missed'],539)
                subset = list(plan(2,15,True))[:2]
                score('uhd',2,1120,uhd_trials=subset)
                self.assertEqual([int(r['moving_samples']) for r in rows(tmp/'uhd','capture.csv')],
                                 [2240]*4+[4480]*2)
                labels = [r['comparison'] for r in rows(tmp/'uhd','paired.csv')]
                self.assertEqual(labels,['720p_to_1080p','720p_to_2160p','1080p_to_2160p']*2+
                                 ['repeat_1280','repeat_1920','repeat_3840'])
                with self.assertRaisesRegex(ValueError,'duplicate'):
                    score('invalid',2,1120,uhd_trials=subset*2)
                with self.assertRaisesRegex(ValueError,'unmatched'):
                    score('invalid',4,1120,uhd_trials=subset)
                (tmp/'film.json').write_bytes(b'modified')
                with self.assertRaisesRegex(ValueError,'changed source'):
                    next(load(tmp/'base',2,1024))

    def test_variant_and_input_hash(self):
        base,high = list(schedule(2)),list(schedule(2,1120))
        for a,b in zip(base,high):
            self.assertEqual(a[:-1],b[:-1])
            args = b[-1]
            self.assertEqual(args[0],a[-1][0]+'_C1120')
            self.assertEqual(args[args.index('--cube')+1],'1120')
            self.assertEqual([x.replace('1120','1024') for x in args[1:]],a[-1][1:])
        with self.assertRaises(ValueError):
            list(schedule(2,512))
        info = dict(cube=1120,fleet_cube=1120,lenses=dict(cam0=dict(direct=True,cached_detail=True,
                                                              moving_samples_across=2240)))
        verify_source(info,1120)
        info['lenses']['cam0']['moving_samples_across'] = 2048
        with self.assertRaises(ValueError):
            verify_source(info,1120)
        with TemporaryDirectory() as tmp:
            for name in ('Live.mp4','film.json','trial.json','timestamps.csv'):
                (Path(tmp)/name).write_bytes(b'xyz')
            hashes = input_hashes(Path(tmp))
            (Path(tmp)/'Live.mp4').write_bytes(b'new')
            self.assertNotEqual(hashes,input_hashes(Path(tmp)))

    @patch('airwatch.source_delta.camera',return_value=np.zeros(4))
    def test_source_contrast(self,_camera):
        stats = dict(cube=1024,moving_samples=2048,delivery_fps=30,age_ms95=40,compute95_ms=10,over_budget=0)
        f = dict(frame='0',found='True',correct='True',visual_correct='True',angle='0.01',
                 visual_identified='True',candidate='DA42')
        a = ({},SimpleNamespace(scene=np.array([10.])),{'rain':1},stats,[decision(f)])
        b = deepcopy(a)
        b[-1][0] = decision(dict(frame='0',found='False',correct='False'))
        summary,poses = contrast(a,b)
        self.assertEqual((summary['losses'],summary['other_missed'],poses[0]['paired']),(1,1,0))
        b[1].scene[0] += .01
        with self.assertRaises(ValueError):
            contrast(a,b)
        for bad in [dict(f,found='False'),dict(f,visual_correct='0'),dict(f,angle='')]:
            with self.assertRaises(ValueError):
                decision(bad)

    def test_guard_band_and_readback_budget(self):
        a = budget(1920,6.5,2048)
        b = budget(3840,6.5,4096)
        self.assertEqual(a['source_per_pixel'],b['source_per_pixel'])
        self.assertLess(b['source_per_pixel'],1.)
        self.assertEqual(b['atlas_mib'],675.)
        self.assertEqual(b['one_eye_mib'],112.5)
        self.assertEqual(b['copy_mib_s_30'],1687.5)
        for fov in (6.5,8.):
            minimum = budget(3840,fov,4096)['min_plate_64']
            self.assertGreaterEqual(budget(3840,fov,minimum)['source_per_pixel'],1.)
            self.assertLess(budget(3840,fov,minimum-64)['source_per_pixel'],1.)
        for args in [(0,6.5,2048),(1920,0,2048),(1280,8,0)]:
            with self.assertRaises(ValueError):
                budget(*args)

    def test_conditional_pose_common_exposures(self):
        def good(i,v):
            return dict(frame=i,visual_correct=True,correct=True,range_pct=v,err_m=v*10,height=v*2,
                        heading=v*3,pitch=v*4,roll=v*5)
        left = [good(0,50),good(1,2),good(2,4),good(3,20),dict(frame=4,visual_correct=True,correct=True)]
        right = [dict(good(0,100),visual_correct=False),good(1,1),good(2,3),
                 dict(good(3,10),correct=False),good(4,70)]
        result = {r['measure']:r for r in paired_pose(left,right)}
        self.assertEqual(len(result),6)
        self.assertEqual(result['position_m'],dict(measure='position_m',frames=5,base_available=4,
                         other_available=3,paired=2,base_50=30,base_95=39,other_50=20,other_95=29))
        self.assertEqual(result['roll_deg']['other_50'],10)
        self.assertTrue(all(r['base_95'] is None for r in paired_pose(left,[{'frame':i} for i in range(5)])))
        with self.assertRaises(ValueError):
            list(paired_pose(left,right[::-1]))
        for bad in [dict(good(0,2),heading=np.nan),dict(good(0,1),roll=-1)]:
            with self.assertRaises(ValueError):
                list(paired_pose([bad],[good(0,2)]))

    def test_counterbalanced_single_eye(self):
        plan = list(schedule(2))
        self.assertEqual([e for a,p,n,e,args in plan],
                         [1280,1920,1920,1280,1920,1280,1280,1920])
        self.assertEqual(len({r[-1][0] for r in plan}),8)
        for actor,phase,take,edge,args in plan:
            for flag in ('--offline','--compact','--detail','--diamond-step'):
                self.assertIn(flag,args)
            for flag,value in (('--runway-actor',actor),('--program',phase),('--edge',str(edge)),
                               ('--cap','30'),('--active','1'),('--film-eye','0')):
                self.assertEqual(args[args.index(flag)+1],value)
        for invalid in (1,99):
            with self.assertRaises(ValueError):
                list(schedule(invalid))

    def test_condition_signature(self):
        base = dict(edge=1280,stats=dict(age=4),weather=dict(t=1,density=.12,clouds=dict(t=8,height=400)))
        new = deepcopy(base)
        new.update(edge=1920,stats=dict(age=12))
        new['weather']['clouds']['t'] = 500
        self.assertEqual(conditions(base),conditions(new))
        new['weather']['density'] = .14
        self.assertNotEqual(conditions(base),conditions(new))

    def test_timing_validates_boundaries(self):
        index = np.arange(541)
        t = index/30
        data = np.stack([t,t+.036,t+.041,t+100,index,index+200],axis=1)
        stats = dict(n=541,first_eye_only=True,p95_age_ms=41,skipped=0,gpu_skips=0,
                     wall_speed=1.,delivery_fps=30.)
        result = timing(dict(stats=stats),data)
        self.assertEqual(result['readback_ms95'],36.)
        self.assertEqual(result['reader_ms95'],5.)
        self.assertEqual(result['age_ms95'],41.)
        for update in [dict(first_eye_only=False),dict(gpu_skips=1),dict(p95_age_ms=73)]:
            with self.assertRaises(ValueError):
                timing(dict(stats=dict(stats,**update)),data)
        for column in range(6):
            copy = data.copy()
            copy[10,column] = data[9,column]
            with self.assertRaises(ValueError):
                timing(dict(stats=stats),copy)

    def test_paired_angles_and_answer_counts(self):
        def found(i,a,label):
            return dict(frame=i,found=True,visual_identified=bool(label),visual_correct=label=='DA62',
                        candidate=label,angle=a)
        missing = dict(frame=0,found=False)
        left = [missing,found(1,.05,'DA62'),found(2,.04,'DA62'),found(3,.05,None)]
        right = [found(0,1.,'DA62'),found(1,.05,None),found(2,.04,'DA42'),found(3,.05,'DA62')]
        result = compare(left,right)
        self.assertEqual(result['other_angle95'],.05)
        self.assertEqual(result['common'],3)
        self.assertEqual(result['base_missed'],1)
        self.assertEqual(result['other_abstained'],1)
        self.assertEqual(result['other_wrong'],1)
        self.assertEqual((result['gains'],result['losses'],result['changes']),(2,2,4))
        with self.assertRaises(ValueError):
            compare(left,right[::-1])
