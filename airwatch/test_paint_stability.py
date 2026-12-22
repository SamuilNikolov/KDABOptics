"""Synthetic matched decisions and completion records. No source recordings required."""
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .paint_stability import aggregate,compare,load_paint,report,VARIANTS,SUBSETS,MODES
from .weather_follow import metrics,tasks
from .score import table


def original():
    return dict(n=10,found=9,decided=7,correct=6,detection_changes=0,decision_changes=0,
                paired=7,switches=0)


def changed():
    return dict(n=10,found=8,decided=6,correct=4,detection_changes=3,decision_changes=3,
                paired=5,switches=1)


class PaintStabilityTests(unittest.TestCase):
    def test_disjoint_deltas_and_denominators(self):
        a = compare(original(),changed())
        self.assertEqual([a[k] for k in ('gained_calls','lost_calls','switches','changed')],[1,2,1,4])
        self.assertEqual([a[k] for k in ('missed','abstained','correct','wrong')],[2,2,4,2])
        b = compare(original(),original())
        rates = aggregate([a,b])
        self.assertEqual(rates['switch_rate'],1/12)
        self.assertEqual(rates['changed_rate'],4/20)
        self.assertEqual(rates['original_correct_rate'],.6)
        none = dict(original(),decided=0,correct=0,paired=0)
        self.assertIsNone(aggregate([compare(none,none)])['switch_rate'])

    def test_impossible_pairs_and_changed_counts(self):
        for change in [dict(n=11),dict(found=4),dict(detection_changes=2),dict(paired=7),
                       dict(switches=6),dict(correct=1),dict(decision_changes=2)]:
            with self.assertRaises(ValueError):
                compare(original(),dict(changed(),**change))

    def fixture(self,root,seed):
        run = f'PaintCheckWide{seed}'
        folder = root/run
        folder.mkdir()
        data = [dict(group='WX_Heavy_'+p,model=a,variant=v,**(original() if v=='original' else changed()))
                for p,a,v in product(MODES,('DA42','DA62'),VARIANTS)]
        table(folder/'full_paint.csv',data)
        cmd = dict(tasks({f'Robust{seed}_detector',f'Wide{seed}_outline',f'Edge{seed}_segment'}))[run]
        info = dict(completed='ok',args=cmd,metrics=metrics(folder,True))
        path = root/'follow'/(run+'.json')
        path.write_text(json.dumps(info))
        return path,info

    @patch('airwatch.paint_stability.analyze')
    def test_complete_seed_grid(self,analyze):
        analyze.return_value = ([dict(family='Wide',actor=a,phase=p,seeds='811 812',
                                      correct_rate_mean=.9,wrong_rate_mean=.02) for a,p in SUBSETS],[])
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'follow').mkdir()
            self.fixture(root,811)
            path,info = self.fixture(root,812)
            summary,seeds,details = report(root,['Wide'],[811,812])
            self.assertEqual((len(summary),len(seeds),len(details)),(14,28,40))
            self.assertEqual(summary[0]['n'],240)
            self.assertEqual(summary[1]['n'],160)
            self.assertEqual(summary[0]['rain_correct'],.9)
            self.assertEqual(summary[0]['changed_rate'],.4)
            path.write_text(json.dumps(dict(info,metrics={})))
            with self.assertRaisesRegex(ValueError,'stale'):
                load_paint(root,'Wide',812)
            path.write_text(json.dumps(info).replace('WX_Heavy','WX_ReserveSquall'))
            with self.assertRaisesRegex(ValueError,'configuration'):
                load_paint(root,'Wide',812)
            with self.assertRaises(ValueError):
                report(root,['Wide'],[811,811])
