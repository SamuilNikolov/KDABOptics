"""No renderer or recordings needed for the controlled sensor comparison tests."""
from copy import deepcopy
import unittest

import numpy as np

from .capture_control import schedule,conditions,timing,compare,paired_pose
from .detail_budget import budget


class CaptureControlTests(unittest.TestCase):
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
