from unittest import TestCase

from .error_episodes import runs


class ErrorEpisodeTests(TestCase):
    def test_skipped_held_frame_does_not_end_a_run(self):
        clock = [(1,2.),(3,2.033),(4,2.067),(5,2.099)]
        self.assertEqual(runs(clock,[1,3,5]),
                         [dict(first=1,last=3,n=2,span_ms=33.),dict(first=5,last=5,n=1,span_ms=0.)])

    def test_clock_gap_breaks_run(self):
        self.assertEqual(len(runs([(1,0.),(2,.1),(3,.201)],[1,2,3])),2)

    def test_bad_ledger_or_clock(self):
        for clock,indices in [([(1,0.)],[1,1]), ([(1,0.)],[2]), ([(1,float('nan'))],[1]),
                              ([(1,0.),(1,.1)],[1]), ([(1,.1),(2,.1)],[1])]:
            with self.assertRaises(ValueError):
                runs(clock,indices)
