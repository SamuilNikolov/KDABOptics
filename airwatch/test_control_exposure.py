import unittest

import numpy as np

from .control_exposure import EYE,assess,draw,episodes,stream,tasks,validate
from .check_exposure import audit,PERIODS
from .exposure_report import summarize


class ControlTests(unittest.TestCase):
    def test_complete_inventory_and_corruption(self):
        methods = ['peak','joint5']
        def blocks():
            for s in tasks():
                n = 5*PERIODS[s['actor']]
                count = n-5 if s['mode'] in ('steady','delayed') else n*9//10
                yield s,{m:dict(packets=n,eligible=count,active=j*3,episodes=j,clusters=j,longest=j*3)
                         for j,m in enumerate(methods)}
        data,summary = summarize(blocks())
        self.assertEqual(audit(data,summary,methods),3400)
        with self.assertRaises(ValueError):
            audit(data[1:],summary,methods)
        summary[-1]['longest'] += 1
        with self.assertRaises(ValueError):
            audit(data,summary,methods)

    def test_clusters_and_one_packet_holes(self):
        ready = np.ones(150,bool)
        flags = np.zeros_like(ready)
        flags[10:12] = True
        flags[13:24] = True
        flags[63] = True
        flags[147:] = True
        times = np.arange(len(ready))/5.
        r = episodes(ready,flags,times)
        self.assertEqual(r['runs'],[2,11,1,3])
        self.assertEqual(r['longest'],11)
        self.assertEqual(r['clusters'],2)
        ready[14] = False
        with self.assertRaises(ValueError):
            episodes(ready,flags,times)

    def test_shared_sensor_draws_and_interruption(self):
        z = draw(np.random.default_rng(71),60)
        def position(t):
            return EYE+np.stack([30.*t,1000.+10.*t,50.+t],axis=-1)
        m = ('peak','joint5')
        normal = list(stream(position,z,'nominal','steady'))
        altered = list(stream(position,z,'nominal','both'))
        self.assertEqual(sum(p.observation is None for p in altered),15)
        for before,after in zip(normal,altered,strict=True):
            np.testing.assert_allclose(after.point-before.point,
                [-6.,-2.,-.2] if before.stamp>=30. else np.zeros(3),atol=1.e-8)
            if after.observation:
                np.testing.assert_array_equal(before.observation['ray_enu'],after.observation['ray_enu'])
        for data,mode in ((normal,'steady'),(altered,'both')):
            scores = assess(data,m)
            spec = dict(mode=mode,profile='nominal')
            validate(spec,scores,m,60)
            scores['peak']['eligible'] -= 1
            with self.assertRaises(ValueError):
                validate(spec,scores,m,60)
