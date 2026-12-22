"""Independent final selection cannot mix aircraft labels, poses or clocks."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from .motion_vote import select,screen,interior
from .fallback_timing import check,summarize,replay
from .run import Analyzer
from .shape import PairedShape


def obs(candidate='DA42',confirmed=True):
    return dict(track=2,candidate=candidate,visual_model=candidate if confirmed else None,
                model=candidate if confirmed else None,type_method='silhouette',
                model_scores={candidate:.91,'C172P':.09},metric={'approx_msl_m':10.} if confirmed else None,
                attitude={'roll':5.} if confirmed else None,ray_enu=[1.,0.,0.],center_px=[60.,50.],
                anchor_px=[61.,50.],width_px=40.,height_px=15.)


class VoteTests(unittest.TestCase):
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
