"""No renderer or recordings needed for the controlled sensor comparison tests."""
from copy import deepcopy
import unittest

import numpy as np

from .capture_control import schedule,conditions,timing,compare


class CaptureControlTests(unittest.TestCase):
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
