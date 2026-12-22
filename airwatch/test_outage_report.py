"""Censoring, interruption and error accounting on synthetic frame histories."""
import unittest

from .outage_report import intervals,recovery,summarize,report


def good(i,track=4):
    return dict(frame=i,decision='correct',track=track,age_ms=20.,late=False)


class OutageTests(unittest.TestCase):
    def test_windows_and_matched_controls(self):
        bounds = list(intervals())
        self.assertEqual(len(bounds),6)
        self.assertEqual(bounds[0],(48,60,138))
        self.assertEqual(bounds[-1],(498,510,540))
        steady = [good(i) for i in range(540)]
        burst = steady.copy()
        for begin,start,end in bounds:
            for i in range(begin,start):
                burst[i] = dict(frame=i,decision='dropped')
            burst[start] = dict(frame=start,decision='missed')
        trials = {('DA42','landing','blue','steady'):steady,('DA42','landing','blue','burst'):burst}
        totals,details = report(dict(x=(dict(patterns=['steady','burst'],hashes={}),trials)))
        self.assertEqual(len(details),12)
        self.assertEqual(totals[0]['slots'],420)
        self.assertEqual(totals[1]['slots'],420)
        self.assertEqual(totals[1]['missed'],6)
        self.assertEqual(totals[1]['recovered_1s_after_timely'],6)
        self.assertEqual(totals[1]['first_located_ms50'],53.333)
        self.assertEqual(totals[0]['sustained_ms50'],153.333)

    def test_change_lateness_and_dropped_frames_restart_streak(self):
        rows = [good(i) for i in range(30)]
        rows[2] = good(2,track=3)
        rows[6] = dict(rows[6],late=True,age_ms=40.)
        rows[10] = dict(frame=10,decision='dropped')
        r = recovery(rows,good(-1,track=3))
        self.assertFalse(r['same_track'])
        self.assertEqual(r['sustained_ms'],520.)
        self.assertEqual(r['dropped'],1)
        self.assertEqual(r['on_time_correct'],28)

    def test_censored_and_wrong_answers(self):
        wrong = [dict(good(i),decision='wrong') for i in range(32)]
        a = recovery(wrong+[good(i) for i in range(32,37)],good(-1))
        b = recovery([dict(frame=i,decision='missed') for i in range(30)],dict(decision='dropped'))
        c = summarize([a,b])
        self.assertEqual(c['windows_wrong'],1)
        self.assertEqual(c['wrong'],32)
        self.assertEqual(c['wrong_first_1s'],30)
        self.assertEqual(c['longest_wrong_frames'],32)
        self.assertEqual(c['recovered_1s'],0)
        self.assertEqual(c['sustained_n'],1)
        self.assertEqual(c['sustained_ms50'],1220.)
        self.assertEqual(c['pairs'],1)
        self.assertIsNone(summarize([b])['first_located_ms50'])
        with self.assertRaises(ValueError):
            recovery(wrong[:29],good(-1))
        with self.assertRaises(ValueError):
            recovery(wrong[:8]+wrong[9:],good(-1))
