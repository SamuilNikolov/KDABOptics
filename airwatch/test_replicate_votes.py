from itertools import product
from unittest import TestCase

from .replicate_votes import AIRFRAMES,PASSES,COATS,COUNTS,reconcile


def fixture():
    clips = {}
    for i,k in enumerate(product(AIRFRAMES,PASSES,COATS)):
        clips[k] = dict(dict.fromkeys(COUNTS,0),target_correct=530,target_missed=10,
                        secondary_missed=415+i%2)
    totals = {k:sum(r[k] for r in clips.values()) for k in COUNTS}
    totals.update(all_correct=2100,repeat_changes=2,paint_changes=9)
    return totals,clips


class RepeatTests(TestCase):
    def test_all_finishes_counted(self):
        totals,clips = fixture()
        report = reconcile(totals,clips)
        self.assertEqual(report['worst_correct'],530)
        self.assertEqual(sum(report[k] for k in COATS),totals['target_correct'])

    def test_impossible_intersection(self):
        totals,clips = fixture()
        for value in (1959,2121):
            with self.assertRaisesRegex(ValueError,'joint coverage'):
                reconcile(dict(totals,all_correct=value),clips)

    def test_reject_missing_clips_or_wrong_totals(self):
        totals,clips = fixture()
        for field in ('target_missed','secondary_wrong','duplicate_calls'):
            with self.assertRaises(ValueError):
                reconcile(dict(totals,**{field:99}),clips)
        clips.popitem()
        with self.assertRaisesRegex(ValueError,'every finish'):
            reconcile(totals,clips)
