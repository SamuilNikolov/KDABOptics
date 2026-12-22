from unittest import TestCase
from unittest.mock import patch

from . import broad_audit as audit


class BroadAuditTests(TestCase):
    def test_improved_coverage_can_still_introduce_errors(self):
        row = audit.paired(['abstained','missed','correct','wrong','correct','abstained'],
                           ['correct','correct','wrong','correct','correct','wrong'])
        self.assertEqual((row['correct_gained'],row['correct_lost']),(3,1))
        self.assertEqual((row['wrong_gained'],row['wrong_lost']),(2,1))
        self.assertEqual((row['wrong_to_right'],row['right_to_wrong']),(1,1))
        for outcome in audit.OUTCOMES:
            self.assertEqual(row[outcome+'_after']-row[outcome+'_before'],
                             row[outcome+'_gained']-row[outcome+'_lost'])

    def test_no_partial_pairs(self):
        for a,b in [([],[]),(['missed'],[]),(['correct'],['unscored']),([['wrong']],[['wrong']])]:
            with self.assertRaises(ValueError):
                audit.paired(a,b)
        with self.assertRaises(ValueError):
            audit.study([811,811])

    def test_no_mismatched_paint_counts(self):
        key = ('DA42','landing','red')
        with patch.object(audit,'SUBSETS',[]),self.assertRaisesRegex(ValueError,'unmatched repaint'):
            list(audit.probe_rows({'Balanced':{key:{'n':3}},'Broad':{key:{'n':4}}}))

    def test_receipt_links_outline_to_both_replays(self):
        marker = {'outputs':{'outline.onnx':'digest'}}
        with patch.object(audit,'inputs',return_value=({},{})),\
                patch.object(audit,'receipt',return_value=marker) as receipt,\
                patch.object(audit,'read',side_effect=[marker,marker,{'inputs':{}}]):
            with self.assertRaisesRegex(ValueError,'stale receipt for PaintCheckBroad811'):
                audit.verify(811)
            for call in receipt.call_args_list[1:]:
                self.assertEqual(call.args[-1],{'Broad811/outline.onnx':'digest'})

    def test_found_angle_excludes_misses_and_includes_abstentions(self):
        clips = {'a':('DA42','landing',[1,2,3])}
        data = {'x':[('missed',float('nan')),('abstained',.3),('correct',.1)]}
        with patch.object(audit,'SUBSETS',[('DA42','landing')]),\
                patch.object(audit,'probe_rows',return_value=[]):
            result = audit.compare(clips,811,data,{'x':{}},[])
        row = result['rain'][0]
        self.assertEqual((row['n'],row['found_deg95'],row['abstained']),(3,.29,1))
