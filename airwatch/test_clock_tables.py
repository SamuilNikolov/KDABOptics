"""Consistency checks using public aggregates, without any local recordings or databases."""
import csv
from pathlib import Path
import unittest


ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'


def table(name,keys,n):
    result={}
    with (ROOT/(name+'.csv')).open(newline='',encoding='utf-8') as f:
        for row in csv.DictReader(f,strict=True):
            k=tuple(row[x] for x in keys.split())
            if k in result or None in row or None in row.values():
                raise ValueError('ambiguous public row')
            result[k]=row
    if len(result)!=n:
        raise ValueError('missing table rows')
    return result


class ClockTableTests(unittest.TestCase):
    def test_matched_transfer(self):
        aligned=table('lag_motion','path condition fit offset_s shift method',840)
        pooled=table('lag_pool','path condition method policy shift',693)
        for (path,condition,method,policy,shift),r in pooled.items():
            old=aligned[path,condition,'curve4','0.5',shift,method]
            matched=int(r['matched'])
            self.assertEqual(matched+int(r['lost']),int(old['usable']))
            self.assertEqual(matched+int(r['extra']),int(r['usable']))
            self.assertEqual(sum(int(r[k]) for k in ('few_donors','outside_grid','no_target','usable')),960)
            if r['lost']=='0' and matched:
                self.assertEqual(r['self_alarm'],old['outside_20m'])
                self.assertEqual(r['self_reverse'],old['opposite'])
                self.assertEqual(r['self_hit'],old['correct_side'])
                self.assertAlmostEqual(float(r['self_mae_m']),float(old['vector_mae_m']),places=4)
        target=table('target_age','path scenario shift method',192)
        for (path,case,shift,method),r in target.items():
            self.assertEqual(sum(int(v) for k,v in r.items() if k.startswith('packets_')),3840)
            base=target[path,case,shift,'common']
            self.assertEqual(int(r['event'])-int(base['event']),int(r['new_event'])-int(r['lost_event']))
            self.assertEqual(int(r['matched'])+int(r['lost_support']),int(base['available']))
            if method=='common' and case=='same':
                p=pooled[path,'pixel','joint','median',shift]
                self.assertEqual(r['available'],p['usable'])
                self.assertEqual(r['event'],p['all_alarm' if shift=='control' else 'all_hit'])
                self.assertEqual(r['reverse'],p['all_reverse'])

    def test_timing_bounds(self):
        faults=table('age_faults','profile peak_ms method fault shift_m',924)
        a=table('envelope','profile peak_ms fault rule shift_m',1176)
        b=table('share_range','profile peak_ms fault rule shift_m',1008)
        for (profile,ms,fault,rule,m),r in a.items():
            if rule=='anchor':
                old=faults[profile,ms,'pair3',fault,m]
                for k in ('correct','wrong','supported','ahead','behind','inside'):
                    self.assertEqual(old[k],r[k])
        for (profile,ms,fault,rule,m),r in b.items():
            if rule in ('unknown','max50') and fault in ('clean','share10','share50','shared') and profile!='ramp':
                old=a[profile,ms,fault,'share100' if rule=='unknown' else 'share50',m]
                for k in ('correct','wrong','supported','ahead','behind','inside','conflicts','missed_age'):
                    self.assertEqual(old[k],r[k])
            if rule=='unknown':
                self.assertEqual((r['conflicts'],r['missed_age']),('0','0'))

    def test_real_review_accounting(self):
        grid=table('relative_peak','target mode penalty rule',80)
        for (target,mode,cost,rule),r in grid.items():
            self.assertNotEqual(r['donor'],target)
            self.assertEqual(sum(int(r[k]) for k in ('correct','wrong','unconfirmed','warmup',
                                                      'precision','screened')),19*6)
            self.assertEqual(int(r['uncertain_issued'])+int(r['uncertain_other']),
                             (4 if target=='bhx' else 5)*6)
            ref=grid[target,mode,cost,'absolute']
            self.assertEqual(int(r['correct'])-int(ref['correct']),
                             int(r['new_correct'])-int(r['lost_correct']))
            self.assertEqual(int(r['wrong'])-int(ref['wrong']),
                             int(r['new_wrong'])-int(r['avoided_wrong']))


if __name__=='__main__':
    unittest.main()
