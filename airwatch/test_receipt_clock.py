import csv
from pathlib import Path
import unittest

import numpy as np

from .receipt_clock import asof,bounds
from .receipt_report import report
from .receipt_study import classify,witness


class ReceiptClockTests(unittest.TestCase):
    def test_latest_completed_query_by_receiver_time(self):
        t=[[.002,.101,.210,.322,.54]]
        stamps=[0.,.1,.2,.3,.4]
        done=[.025,.14,.25,np.nan,.62]
        a=asof(t,stamps,done,[[0.]],'now')
        b=asof(t,stamps,done,[[0.]],'wait50')
        self.assertEqual(a.tick.tolist(),[[-1,0,1,2,-1]])
        self.assertEqual(b.tick.tolist(),[[0,1,2,2,-1]])
        c=asof(t,stamps,done,[[.015]],'wait100')
        self.assertEqual(c.tick.tolist(),[[-1,0,1,2,4]])
        self.assertTrue(np.isnan(a.observed_s[0,-1]))

    def test_reject_clock_inconsistencies(self):
        for done in ([.1,.05],[0.,.099],[0.,np.inf]):
            with self.assertRaises(ValueError):
                asof([[.1]],[0.,.1],done,[[0.]],'now')
        with self.assertRaises(ValueError):
            asof([[.1,.1]],[0.,.1],[.02,.12],[[0.]],'now')

    def test_report_shift_cannot_select_clock(self):
        age=np.full((1,5),.12)
        delay=np.full_like(age,.5)
        frame=np.full_like(age,-.1)
        v=np.full_like(age,60.)
        ok=np.ones_like(age,bool)
        residual=-v*(frame+delay+age)
        for kind in ('verified','shared','primary','partial','prefer','reserve'):
            prob=np.array([[.6,.2,.7,.1,.8]])
            tag=witness(kind,age,delay,np.zeros_like(age),prob)
            def result(displacement):
                return bounds(v,residual+displacement,ok,frame,age,tag,kind)
            lo,hi,n,used=result(0.)
            moved=result(25.)
            np.testing.assert_allclose(moved[0],lo+25.)
            np.testing.assert_allclose(moved[1],hi+25.)
            if kind in ('shared','primary'):
                self.assertLess(hi[0],-20.)
            else:
                self.assertTrue(lo[0]<=0.<=hi[0])
            if kind=='prefer':
                self.assertEqual((n[0],used[0]),(3,3))
            if kind=='reserve':
                self.assertAlmostEqual(hi[0]-lo[0],68.4)

    def test_unavailable_and_existing_alerts(self):
        self.assertEqual(classify(2,1),'both_short')
        self.assertEqual(classify(4,2),'late_short')
        self.assertEqual(classify(1,4),'early_short')
        a=report([(-26.,-20.,0,4),(-4.,4.,2,4),(5.,23.,3,3)])
        self.assertEqual((a['behind'],a['inside'],a['unresolved']),(1,1,1))
        self.assertEqual(a['minus25'],2)
        self.assertEqual(a['new_minus25'],1)
        self.assertEqual(a['new_plus25'],2)
        self.assertEqual(a['from_inside_plus25'],1)

    def test_reconcile_published_reports(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'receipt_coverage.csv').open() as f:
            support={(r['queue'],r['budget'],r['method']):r for r in csv.DictReader(f)}
        with (root/'receipt_decisions.csv').open() as f:
            results=list(csv.DictReader(f))
        with (root/'receipt_groups.csv').open() as f:
            groups=list(csv.DictReader(f))
        self.assertEqual((len(support),len(results),len(groups)),(12,720,480))
        for key,r in support.items():
            self.assertEqual(sum(int(r[k]) for k in ('lost','no_recent_frame','no_fit','slow','used')),38400)
            self.assertEqual(sum(int(r[k]) for k in ('early_short','late_short','both_short','ready')),3840)
            if key[1]=='now':
                self.assertEqual(int(r['finished_after_receipt']),0)
        self.assertEqual(len({r['eligible'] for r in results if r['sample']=='shared'}),1)
        for r in results+groups:
            def n(k):
                return int(r[k])
            self.assertEqual(sum(map(n,('ahead','behind','inside','unresolved'))),n('eligible'))
            for sign,already in [('minus','behind'),('plus','ahead')]:
                for shift in ('25','40'):
                    k=sign+shift
                    self.assertEqual(n(k)-n(already),n('new_'+k))
                    self.assertTrue(n('from_inside_'+k)<=min(n('inside'),n('new_'+k)))
            if r.get('sample')!='available':
                continue
            condition=r['queue'],r['budget'],r['method']
            self.assertEqual(n('eligible'),int(support[condition]['ready']))
            if condition[:2]==('one','wait50'):
                for kind in ('sky','passage'):
                    selected=[x for x in groups if x['group']==kind and all(x[k]==r[k]
                              for k in ('method','pattern','clock'))]
                    for field in ('eligible','inside','behind','ahead','unresolved','minus25','plus25'):
                        self.assertEqual(sum(int(x[field]) for x in selected),n(field))
