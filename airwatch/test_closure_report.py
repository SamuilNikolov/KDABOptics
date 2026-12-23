from itertools import product
import unittest

from . import check_closure as check,closure_report as report


def item(p,c):
    xy = [0.,0.] if c=='nominal' else [3.,0.]
    v = [*xy,0.]
    values = {n:{m:v for m in check.METHODS} for n in check.LIMITS}
    return dict(position=p,case=c,measured=values,expected=values,target=xy,
                optical=dict(ray=dict(status='verified',value=xy),span=dict(status='absent',value=None)))


class ClosureTables(unittest.TestCase):
    def test_counts(self):
        x = item('noisy','side5')
        a = item('noisy','nominal')
        for n,k in product(check.LIMITS,check.SCALES):
            stats,values = report.stats(x,a,a,n,'linear',k)
            self.assertEqual(stats['internal'],n=='35')
            self.assertEqual(stats['optical_only'],n=='20' and k=='ray')
            self.assertEqual(stats['both'],n=='35' and k=='ray')
            self.assertEqual(stats['unverified_internal'],n=='35' and k=='span')
            self.assertEqual('optical_error' in values,k=='ray')

    def test_table(self):
        arms = [item(p,c) for p,c in check.ARMS]
        # A small fixture retaining all 24 clips, 12 repeats, the paired grid and all subgroups.
        clips = [f'WX_{w}_{phase}_{actor}' for w,phase,actor in product(
            ('Heavy','ReserveLight','ReserveSquall'),('landing','departure'),
            ('DA42','DA62','B739','A320neo','C172P')) if w!='Heavy' or actor.startswith('DA')]
        data = list(report.summarize((dict(clip=c),arms) for c in clips))
        previous = []
        for r in data:
            for k in (*check.COUNTS,*(x+'_n' for x in check.MEASURES)):
                r[k] *= 12
            if (r['method']=='endpoints' and r['intervals']=='20'
                    and r['position'] in check.check_chord.POSITIONS and r['case'] in check.check_chord.CASES):
                previous.append(dict(r,method=r['scale']))
        self.assertEqual(check.reconcile(data,clips,previous),200448)
        data[-1]['both'] += 1
        with self.assertRaises(ValueError):
            check.reconcile(data,clips,previous)
