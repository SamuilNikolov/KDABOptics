"""Guarded publication must not alter the tracker or leave a stale position."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

from .guard_review import verify,audit
from .release import guard_demand
from .run import Analyzer
from .test_motion_vote import obs


class GuardReviewTests(unittest.TestCase):
    def test_filter_depends_only_on_the_two_evidence_flags(self):
        for fallback in (True,False):
            for sustained in (True,False):
                source = dict(obs(),residual_fallback=fallback,sustained=sustained,size_range_m=420.,
                              conditional_span_m=13.,family='light_twin')
                saved = deepcopy(source)
                after = guard_demand(source)
                self.assertEqual(source,saved)
                self.assertEqual(guard_demand(after),after)
                if not (fallback and sustained):
                    self.assertIs(after,source)
                    continue
                self.assertTrue(after['demand_withheld'])
                self.assertEqual(after['status'],'bearing_only')
                for k in ('ray_enu','center_px','anchor_px','track','model_scores','candidate'):
                    self.assertEqual(after[k],source[k])
                for k in ('visual_model','model','attitude','metric','conditional_span_m','family'):
                    self.assertIsNone(after[k])
                for k in ('residual_fallback','sustained','size_range_m'):
                    self.assertNotIn(k,after)

    def test_guard_requires_demand_and_sustained_margins(self):
        for opts in ({},dict(demand_fallback=True),dict(sustain=True)):
            with self.assertRaisesRegex(ValueError,'on-demand'):
                Analyzer({0:SimpleNamespace()},guard_demand=True,**opts)

    def test_verify_full_observation_and_strict_clock(self):
        source = dict(obs(),residual_fallback=True,sustained=True)
        before = [dict(frame=2,t=1.,observations=[source])]
        live = dict(serial=2,t=1.,epoch=1,compute_ms=18.,observations=[guard_demand(source)])
        self.assertEqual(verify(before,[live])['withheld'],1)
        self.assertEqual(verify(before,[live])['ms95'],18.)
        for override in (dict(observations=[source]),dict(epoch=2),dict(t=1.01),
                         dict(observations=[dict(guard_demand(source),anchor_px=[0.,0.])]),
                         dict(compute_ms=float('nan'))):
            with self.assertRaises(ValueError):
                verify(before,[dict(live,**override)])
        with self.assertRaises(ValueError):
            verify(before,[])

    def test_report_labels_are_downstream(self):
        source = dict(obs(),residual_fallback=True,sustained=True,score=.52)
        frames = [dict(frame=10,observations=[source,dict(source,track=4,sustained=False)])]
        links = {(10,2):dict(match='secondary',reference='DA62',visual='DA42'),
                 (10,4):dict(match='target',reference='DA42',visual='DA42')}
        for actor in ('DA42','DA62'):
            links[10,2]['reference'] = actor
            totals,changes = audit(frames,links)
            self.assertEqual(totals['target_correct'],1)
            self.assertEqual(totals['secondary_observations'],1)
            self.assertEqual(totals['secondary_wrong']+totals['secondary_correct'],0)
            self.assertEqual([r['track'] for r in changes],[2])
        del links[10,4]
        with self.assertRaises(ValueError):
            audit(frames,links)
