import csv
from collections import defaultdict
import unittest

from .revision_model import ROOT,BANDS,POINTS,HORIZONS,load
from .revision_budget import BUDGETS


def table(name):
    with (ROOT/(name+'.csv')).open(encoding='utf8') as f:
        return list(csv.DictReader(f))


class RevisionTables(unittest.TestCase):
    def test_calibration(self):
        spec = load()
        self.assertEqual((spec['groups'],spec['rank']),(838,756))

    def test_fixed_support_across_estimators(self):
        for role,n,sizes in [('fixed',360,['15','25','60']),('test',1440,['continuous'])]:
            groups = defaultdict(list)
            for r in table(role):
                self.assertEqual(int(r['n']),n)
                self.assertEqual(2*int(r['controls']),n)
                self.assertIn(r['size'],sizes)
                self.assertEqual(int(r['responses']),int(r['false'])+int(r['shifted_hits']))
                self.assertEqual(int(r['within5']),int(r['ahead'])+int(r['behind']))
                self.assertLessEqual(int(r['within5']),int(r['signed']))
                self.assertLessEqual(int(r['signed']),int(r['shifted_hits']))
                if float(r['horizon_s'])==0.:
                    self.assertEqual(int(r['updated']),0)
                for band in BANDS:
                    self.assertLessEqual(int(r[band+'_joint']),int(r['active_groups']))
                    self.assertLessEqual(int(r[band+'_covered']),int(r['responses']))
                    self.assertLessEqual(int(r[band+'_accurate_direction']),int(r['within5']))
                groups[r['case'],r['size']].append(r)
            self.assertEqual(len(groups),9*len(sizes))
            for rows in groups.values():
                self.assertEqual(len(rows),len(POINTS)*len(HORIZONS))
                self.assertEqual({(r['model'],float(r['horizon_s'])) for r in rows},
                                 {(m,h) for m in POINTS for h in HORIZONS})
                for key in ('shifted_hits','false','active_groups','early','unverified'):
                    self.assertEqual(len({r[key] for r in rows}),1)
                for m in POINTS:
                    for b in BANDS:
                        self.assertEqual(len({r[b+'_joint'] for r in rows if r['model']==m}),1)

    def test_clock_sweep_reconciles(self):
        groups = defaultdict(dict)
        baseline = {(r['case'],r['size']):r for r in table('fixed')
                    if r['model']=='raw' and float(r['horizon_s'])==0.}
        data = table('budget')
        self.assertEqual(len(data),4*3*3*len(BUDGETS))
        for r in data:
            groups[r['case'],r['size'],int(r['ms'])][r['aircraft']] = r
        for (case,size,ms),g in groups.items():
            self.assertEqual(set(g),{'all','DA62','A320neo'})
            for key in ('controls','n','false','alerts','signed','within5','ahead','behind'):
                self.assertEqual(int(g['all'][key]),int(g['DA62'][key])+int(g['A320neo'][key]))
            if ms==0:
                for key in ('within5','false','signed'):
                    self.assertEqual(g['all'][key],baseline[case,size][key])
            else:
                prev = groups[case,size,BUDGETS[BUDGETS.index(ms)-1]]
                for family,row in g.items():
                    for key in ('alerts','false'):
                        self.assertLessEqual(int(row[key]),int(prev[family][key]))
