from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from .rate_replay import MODES,selected,check,simulate


class RateTests(TestCase):
    def test_exact_integer_schedules(self):
        schedules = {k:[i for i in range(540) if selected(k,i)] for k in MODES}
        self.assertEqual([len(schedules[k]) for k in MODES],[180,270,270,432])
        self.assertEqual(schedules['regular10'],list(range(0,540,3)))
        self.assertEqual(schedules['regular15'],list(range(0,540,2)))
        self.assertEqual(set(np.diff(schedules['burst15'])),{1,7})
        self.assertEqual(set(np.diff(schedules['periodic24'])),{1,2})
        with self.assertRaises(ValueError):
            selected('bad',0)

    def test_skips_preserve_real_time_and_never_repeat_observations(self):
        ticks = np.arange(540)/30+2.
        frame = np.zeros((1080,1920,3),'u1')
        for mode in MODES:
            rec = SimpleNamespace(scene=ticks,crop=lambda image:image,
                                  frames=lambda **kw:enumerate([frame]*540))
            engine = Mock()
            engine.step.return_value = [{'track':1}]
            rows = simulate(rec,mode,engine)
            self.assertEqual([c.args[1] for c in engine.step.call_args_list],
                             [t for i,t in enumerate(ticks) if selected(mode,i)])
            for i,row in enumerate(rows):
                self.assertEqual(row['frame'],i)
                self.assertEqual(row['t'],ticks[i])
                self.assertEqual(bool(row['observations']),selected(mode,i))
                self.assertEqual(row['compute_ms'] is not None,selected(mode,i))

    def test_mask_and_clock_validation(self):
        ticks = np.arange(540)/30
        rows = [dict(frame=i,t=t,observations=[],compute_ms=1. if i%2==0 else None)
                for i,t in enumerate(ticks)]
        check(ticks,rows,'regular15')
        with self.assertRaises(ValueError):
            check(ticks,rows,'burst15')
        with self.assertRaises(ValueError):
            check(ticks[:-1],rows[:-1],'regular15')
        rows[1]['observations'] = [{'track':1}]
        with self.assertRaises(ValueError):
            check(ticks,rows,'regular15')
        rows[1]['observations'] = []
        rows[0]['compute_ms'] = float('nan')
        with self.assertRaises(ValueError):
            check(ticks,rows,'regular15')
