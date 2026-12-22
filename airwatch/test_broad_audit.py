from unittest import TestCase
from unittest.mock import patch

from . import broad_audit as audit


class BroadAuditTests(TestCase):
    def test_width_interaction_pairs_seeds_before_aggregation(self):
        data = [dict(family=f,seed=s,n=20,correct=n)
                for f,ns in [('Balanced',[3,7]),('Broad',[5,6]),('Twin',[2,4]),('Wide',[4,9])]
                for s,n in enumerate(ns,1)]
        lo,hi,cross = audit.width_effects(data[::-1],[1,2],'correct')
        self.assertEqual((lo['mean_pp'],hi['mean_pp'],cross['mean_pp']),(2.5,17.5,15))
        self.assertEqual((cross['increased'],cross['tied'],cross['decreased']),(1,1,0))
        for bad in (data[:-1],data+[data[0]],[dict(data[0],n=19),*data[1:]]):
            with self.assertRaises(ValueError):
                audit.width_effects(bad,[1,2],'correct')

    def test_totals_reconcile_repeated_and_unique_exposures(self):
        row = dict(actor='DA62',phase='landing',n=2,correct=1,wrong=1,missed=0,abstained=0,seed=811)
        rain = [dict(row,family=f) for f in (*audit.CONTROLS,'Broad')]
        paint = [dict(r,area=area,paired=1,switches=1,gained_calls=0,lost_calls=0,changed=1)
                 for r in rain for area in audit.PROBES]
        hist = [dict(row,frames=2,correct=4,wrong=4)]
        report = dict(rain=rain,paint=paint,persistence=hist)
        with patch.object(audit,'SUBSETS',[('DA62','landing')]):
            self.assertEqual(len(list(audit.totals(report,[811]))),12)
            with self.assertRaises(ValueError):
                list(audit.totals(report,[811,812]))
            paint[0]['changed'] = 0
            with self.assertRaisesRegex(ValueError,'paint transitions'):
                list(audit.totals(report,[811]))
            hist[0]['frames'] = 3
            with self.assertRaisesRegex(ValueError,'exposure and training'):
                list(audit.totals(report,[811]))

    def test_persistence_counts_frames_once_and_respects_gaps(self):
        rows = audit.persistence([['wrong','wrong','wrong','correct','missed','correct'],
                                  ['wrong','wrong','wrong','abstained','abstained','wrong']],
                                 [0,1,4,5,6,7],[10]*6,[100]*6)
        clean,mixed,repeated = rows
        self.assertEqual((clean['frames'],clean['no_calls'],clean['any_correct']),(2,1,1))
        self.assertEqual((mixed['any_correct'],mixed['wrong_per_frame']),(1,1))
        self.assertEqual((repeated['frames'],repeated['wrong'],repeated['longest_consecutive_frames']),(3,6,2))
        self.assertEqual(sum(row['frames'] for row in rows),6)

    def test_persistence_rejects_bad_outcomes_or_geometry(self):
        cases = [(['correct','extra'],[1,2],[20,45]),(['correct','wrong'],[2,2],[10,10]),
                 (['wrong'],[2],[1,1]),(['missed','correct'],[1,2],[1,float('nan')])]
        for states,indices,width in cases:
            with self.assertRaises(ValueError):
                audit.persistence([states],indices,[10,10],width)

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
