import unittest
from types import SimpleNamespace

import numpy as np

from .fragment_challenge import cameras,project,trial
from .fragment_guard import compare,features
from .stage_timer import StageTimer,average


class FragmentTests(unittest.TestCase):
    def setUp(self):
        self.eyes=cameras()

    def test_same_direction_different_depth(self):
        for case in ('parallel','partial_neighbor'):
            self.assertEqual(trial(self.eyes,case,800,0.,0),{'image':60})
        self.assertEqual(trial(self.eyes,'crossing',800,0.,0),{})

    def test_unresolved_close_neighbor(self):
        for case in ('indistinguishable','fragment'):
            self.assertEqual(trial(self.eyes,case,800,0.,0),{'image':60,'stereo':60})

    def test_never_backdate_when_other_lock_arrives_late(self):
        p=np.tile([0.,800.,0.],(91,1))
        noise=np.zeros((len(p),2,2))
        a=60,project(self.eyes,p+[6.6,0.,0.],4.,noise)
        b=75,project(self.eyes,p,8.,noise)
        self.assertEqual(compare(a,b,74),{})
        self.assertEqual(compare(a,b,75),{'image':75,'stereo':75})
        self.assertEqual(compare(b,a,90),{})

    def test_exclude_current_slot_and_later_data(self):
        p=np.tile([0.,800.,0.],(100,1))
        noise=np.zeros((len(p),2,2))
        other=p+[6.6,0.,0.]
        other[60:]+=np.array([0.,90.,0.])
        a=60,project(self.eyes,other,4.,noise)
        b=60,project(self.eyes,p,8.,noise)
        self.assertEqual(compare(a,b,90),{'image':60,'stereo':60})
        sparse=60,tuple(v[42:] for v in a[1])
        self.assertEqual(compare(sparse,b,60),{})

    def test_invalid_size_and_time(self):
        d=dict(width_px=1.,anchor_px=[600.,300.])
        for bad in ([(3,d,d),(3,d,d)],[(0,d,dict(d,width_px=0.))]):
            with self.assertRaises(ValueError):
                features(self.eyes,bad)


class StageTests(unittest.TestCase):
    def test_reset_and_isolation(self):
        def identity(v):
            return v
        engine=SimpleNamespace(search=SimpleNamespace(detect=identity),
            tracker=SimpleNamespace(step=identity),_describe=identity,_filter=identity,
            primary=object())
        tracker=SimpleNamespace(engine=engine,cost=25.)
        timer=StageTimer(tracker)
        self.assertIs(engine._describe(engine.primary),engine.primary)
        self.assertEqual(engine._describe(2),2)
        self.assertEqual(engine.search.detect(3),3)
        self.assertEqual(engine.tracker.step(4),4)
        self.assertEqual(engine._filter(5),5)
        self.assertAlmostEqual(sum(timer.finish(tracker)),25.)
        self.assertEqual(timer.finish(tracker),[0.]*5+[25.])
        tracker.engine=None
        with self.assertRaises(ValueError):
            timer.finish(tracker)

    def test_parallel_cost_is_not_sum_of_means(self):
        a=[1.,0.,0.,0.,0.,1.]
        b=[5.,0.,0.,0.,0.,1.]
        data=dict(summary=dict(frames=2),samples=[dict(stages=[a,b]),dict(stages=[b,a])])
        self.assertEqual(average(data)['search_ms'],3.)
        self.assertEqual(average(data)['slower_mean_ms'],6.)
        b[0]=float('nan')
        with self.assertRaises(ValueError):
            average(data)
