import csv
from pathlib import Path
import unittest

import numpy as np

from . import projective_delivery as delivery
from .projective_budget import changes
from .queue_deadlines import deliver


def estimates():
    n=len(delivery.Q)
    a=np.zeros((n,2,3))
    a[:,0,0]=100.*delivery.Q
    a[:,1,0]=100.
    return a,np.zeros(n,bool),np.full(n,'B739',object)


class ProjectiveDeliveryTests(unittest.TestCase):
    def test_serial_parallel_and_backlog(self):
        service=[(0,.02,.03,.005),(1,.010,.015,0.),(5,.01,.01,.001)]
        parallel=list(delivery.clock(service,'parallel'))
        serial=list(delivery.clock(service,'serial'))
        stress=list(delivery.clock(service,'parallel_extra8'))
        np.testing.assert_allclose([r[-1] for r in parallel],[.035,.050,5/30+.011])
        np.testing.assert_allclose([r[-1] for r in serial],[.055,.080,5/30+.021])
        np.testing.assert_allclose([r[-1] for r in stress],[.043,.066,5/30+.019])
        for bad in [service[::-1],[(3,.02,-.01,.004)],[(2,np.nan,0,0)]]:
            with self.assertRaises(ValueError):
                list(delivery.clock(bad,'parallel'))

    def test_prior_state_only(self):
        x,flags,votes=estimates()
        flags[0]=True
        done={s:s/30.+.14 for s in range(480)}
        result,src,reasons=delivery.select((x,flags,votes),done,'now200')
        self.assertEqual(list(src[:4]),[-1,-1,0,1])
        self.assertEqual(reasons[:4],['late','late','unsupported','supported'])
        np.testing.assert_allclose(result[0][2:],x[2:])
        self.assertTrue(all(t is None for t in result[2]))
        self.assertFalse(np.any(np.isfinite(delivery.select((x,flags,votes),done,'now100')[0][0])))

    def test_existing_policies(self):
        est=estimates()
        est[0][20:24]=np.nan
        done={s:s/30.+(.042 if s%5 else .16) for s in range(480)}
        for mode,base in [('offline','exact'),('now200','project0'),('wait50','wait50'),
                          ('wait100','wait100'),('project50','project50'),('project100','project100')]:
            out,ids,why=delivery.select(est,done,mode)
            ref,ticks,reasons=deliver(est,done,base)
            np.testing.assert_array_equal(ids,ticks)
            self.assertEqual(why,reasons)
            for a,b in zip(out,ref):
                np.testing.assert_array_equal(a,b)

    def test_missed_calls_counted_in_both_directions(self):
        row=dict(low_m=-5.,high_m=5.,control='clear',minus40='behind',plus40='ahead',support_code='clear')
        absent=dict.fromkeys(row)
        v=changes({0:absent,1:row},{0:row,1:absent})
        self.assertEqual((v['paired'],v['available'],v['lost'],v['gained']),(0,1,1,1))
        for direction in ('minus25','plus25'):
            self.assertEqual(v['added_'+direction],1)
            self.assertEqual(v['lost_'+direction],1)

    def test_aggregate_changes(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'stereo_budget.csv').open() as f:
            rows={(r['mode'],r['queue'],r['sky'],r['policy']):r for r in csv.DictReader(f)}
        self.assertEqual(len(rows),162)
        for (m,q,s,p),r in rows.items():
            ref=rows[m,q,s,'offline']
            def n(k):
                return int(r[k])
            self.assertEqual(n('ticks'),sum(map(n,['positions','late','unsupported','no_fix','unprocessed'])))
            self.assertEqual(n('shared_ticks')+n('lost_ticks'),int(ref['positions']))
            self.assertEqual(n('shared_ticks')+n('new_ticks'),n('positions'))
            self.assertEqual(n('paired')+n('lost'),int(ref['available']))
            self.assertEqual(n('paired')+n('gained'),n('available'))
            for k in ('minus25','plus25','false'):
                self.assertEqual(n(k),int(ref[k])+n('added_'+k)-n('lost_'+k))
            if p.startswith('wait'):
                self.assertEqual(n('projected'),0)
                self.assertEqual(n('gained'),0)
        with (root/'stereo_service.csv').open() as f:
            services=list(csv.DictReader(f))
        self.assertEqual(len(services),9)
        for r in services:
            self.assertTrue(int(r['late100'])<=int(r['late50'])<=int(r['late33'])<=int(r['processed']))
