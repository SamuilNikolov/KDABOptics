from pathlib import Path
import unittest

import numpy as np

from .epoch_demo import events,load as tape
from .freshness_trials import draw
from .latency_bank import SHIFTS,histories,simulate
from .sequence_data import SCHEMA,SPLITS,names,replay
from .sequence_eval import collect,candidates
from .sequence_fit import K,encode,infer
from .sequence_policy import rules,revisions
from .sequence_repeat import agreement
from .sequence_stream import bundle,SequenceStream
from .sequence_witness import START,COUNT
from .transfer_data import held


class TestSequence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = bundle()

    def test_disjoint(self):
        seen = set()
        for k,(seed,count) in SPLITS.items():
            ids = set(range(seed,seed+count))
            self.assertFalse(ids & seen)
            seen.update(ids)
            self.assertTrue(all(held(n)==(k in ('test','stress')) for n in names(k)))
        self.assertFalse(seen & set(range(START,START+COUNT)))

    def test_masking_and_reflection(self):
        x = np.random.default_rng(91).normal(size=(2,len(SCHEMA))).astype('f')
        x[:,3] = 32.
        x[1] = x[0]
        x[1,13:19] = np.nan
        x[1,K+5::6] = np.nan
        vals,_ = encode(x,'motion')
        np.testing.assert_equal(vals[0],vals[1])
        x[1] = x[0]
        x[1,[12,19,20,21]] += 2.
        x[1,K+1::6] += 1.
        x[1,K+4::6] -= .3
        vals,_ = encode(x,'ablated')
        np.testing.assert_equal(vals[0],vals[1])
        x[1] = x[0]
        x[1,[0,1,4,14]] *= -1
        x[1,K::6] *= -1
        x[1,K+5::6] *= -1
        v,q = infer(x,self.assets[1]['invariant'])
        self.assertAlmostEqual(float(v[0]),float(v[1]),places=4)
        np.testing.assert_allclose(q[0],-q[1,::-1],atol=.0001)

    def test_temporal_rules_have_no_lookahead_or_crossing(self):
        old,nets,_ = self.assets
        x = np.ones((8,len(SCHEMA)),dtype='f')
        x[:,[0,1,3,13]] = [6.,25.,35.,5.]
        x[:,9] = [2,3,4,2,3,4,5,6]
        x[-1,1] = -25.
        idx = np.array([0,0,0,1,1,1,1,1])
        elapsed = np.array([0.,1.,1.,0.,1.,3.,1.,1.])
        table = dict(rules(idx,elapsed,x,old,nets))
        np.testing.assert_equal(np.isfinite(table['twice'].score),[0,1,1,0,1,0,1,0])
        np.testing.assert_equal(np.isfinite(table['three'].score),[0,0,1,0,0,0,0,0])
        for k,d in rules(idx[:5],elapsed[:5],x[:5],old,nets):
            np.testing.assert_allclose(table[k].score[:5],d.score,atol=.0001)
            np.testing.assert_allclose(table[k].distance[:5],d.distance,atol=.0001)
        with self.assertRaises(ValueError):
            list(rules(idx,-elapsed,x,old,nets))

    def test_revisions_preserve_first_and_timeout(self):
        idx = np.repeat([0,1,2],5)
        dt = np.tile([0.,1.,1.,1.,.1],3)
        x = np.ones((len(idx),len(SCHEMA)))
        x[8,1] = -1.
        score = np.repeat([1.,1.,0.],5)
        initial,latest = revisions(idx,dt,x,score,.5,x[:,1])
        np.testing.assert_equal(initial,[0,5,-1])
        np.testing.assert_equal(latest,[3,7,-1])

    def test_agreement_requires_both_within_deadline(self):
        a = dict(hit=np.ones(5,bool),valid=np.ones(5,bool),time=np.arange(5.),motion=np.ones(5))
        b = dict(a,time=a['time']+[0.,3.,3.01,0.,0.],motion=np.array([1.,1.,1.,-1.,1.]),
                 hit=np.array([1,1,1,1,0],bool),estimate=np.ones(5))
        np.testing.assert_equal(agreement(a,b)['hit'],[1,1,0,0,0])
        a['time'] += 350.
        b['time'] += 350.
        np.testing.assert_equal(agreement(a,b)['hit'],[1,1,0,0,0])

    def test_original_filter_reconstruction(self):
        name = 'cross_40_750'
        scene = draw(name,18,Path('.'),None)
        p,onset,_,packets,repeats = next(histories(scene,18,name))
        old = simulate(scene,onset,packets,repeats)
        flags = {}
        new = replay(scene,onset,packets,repeats,SHIFTS,flags)
        for k in SHIFTS:
            self.assertEqual(len(new[str(k)]),len(flags[k]))
            self.assertEqual([x[:K] for _,_,_,x in new[str(k)] if abs(x[0])>=2.5],
                             [r[4] for r in old[k]])
            self.assertEqual(sum(flags[k]),sum(bool(r[3]&4) for r in old[k]))

    def test_batch_stream_same_decisions(self):
        from sitegeo import llh
        name = 'cross_40_750'
        count = 0
        for seed in (5,6,7):
            scene = draw(name,seed,Path('.'),None)
            p,start,_,packets,repeats = next(histories(scene,seed,name))
            rows = replay(scene,start,packets,repeats,SHIFTS)
            pool = collect([dict(seed=seed,profile=p,clip=name,rows=rows)])
            old,nets,cuts = self.assets
            policies = dict(candidates(pool,old,nets))
            for index,s in enumerate(SHIFTS):
                stream = [dict(kind='frame',arrival_s=t,data=f) for t,f in scene[5]]
                for i,(fix,points) in packets.items():
                    lon,lat,h = llh(points[s]).tolist()
                    data = dict(t=float(scene[7][i]),position_t=fix.t,velocity_enu_mps=list(fix.speed),
                                id='A',lon=lon,lat=lat,h=h)
                    stream.append(dict(kind='report',arrival_s=fix.arrival,data=data))
                    stream.append(dict(kind='tick',arrival_s=fix.due))
                    if repeats[i]:
                        stream.append(dict(kind='report',arrival_s=fix.arrival+.85,data=data))
                stream.sort(key=lambda e:(e['arrival_s'],e['kind']=='tick'))
                for key in ('history','twice','history_twice','invariant'):
                    d = policies[key]
                    keep = (d.score>cuts[key]) & (pool.idx==index)
                    actual = [r for r in SequenceStream('A',self.assets,key).run(
                        e for e in stream if e['arrival_s']<=16.) if r['sequence']]
                    np.testing.assert_allclose(pool.time[keep],[r['decision_s']-start for r in actual],atol=.00001)
                    np.testing.assert_allclose(d.distance[keep],[r['sequence']['estimate_m'] for r in actual],atol=.001)
                    count += len(actual)
        self.assertGreater(count,0)

    def test_recorded_prefix(self):
        data = events(tape('diamond'),'combined')
        def run(src):
            return list(SequenceStream('DEMO',self.assets).run(src))
        full = run(data)
        partial = run(data[:len(data)*3//4])
        self.assertEqual(partial,full[:len(partial)])
        hits = [x['sequence'] for x in full if x['sequence']]
        self.assertEqual(hits[0]['kind'],'first')
        self.assertTrue(any(h['kind']=='revision' for h in hits))
        self.assertTrue(all(h['since_first_s']<=3. for h in hits if h['kind']=='revision'))
