import unittest

from .angle_sensitivity import decisions_for
from .block_trials import (REFERENCE,Fleet,assess,check,design,inputs,prepare,predict,spatial,
                           station,tasks)
from .pass_assessment import evaluate


class BlockTrials(unittest.TestCase):
    def test_reference_is_unchanged(self):
        fleet = Fleet()
        plan = design()
        for spec in (next(tasks()),list(tasks())[-1]):
            meta,scenes = prepare(fleet,spec,plan['namespace'],'development')
            for profile,scene in scenes:
                if profile not in ('nominal','quick','combined'):
                    continue
                d = spatial(scene,spec['sign'])
                for delay in (0,200):
                    x = inputs(scene,d,delay)
                    old = evaluate(scene,d,*decisions_for(x),(REFERENCE,))['methods'][REFERENCE]
                    new = assess(scene,d,*predict(x))[REFERENCE]
                    for k in ('time','aligned','early'):
                        self.assertEqual(old[k],new[k])
                    self.assertEqual(old['estimate_error'],new['error'])
                    self.assertFalse(any(new['block']))

    def test_bad_split_or_inconsistent_tie(self):
        s = next(tasks())
        r = station(Fleet(),s,design())
        check(s,r)
        row = r['profiles']['quick']['0']['plain']
        i = row['block'].index(True)
        row['split'][i] = row['time'][i]
        with self.assertRaises(ValueError):
            check(s,r)
