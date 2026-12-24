"""Time causality and counterfactual controls for composite reference tracks."""
from dataclasses import replace
from pathlib import Path
import unittest

from .freshness_trials import draw
from .latency_bank import RULES
from .latency_study import summarize
from .peer_clock import PeerClock,PeerTrack,Vote,candidates,SETTLE
from .peer_trials import packets,adjust,agreement,groups,votes


class TestPeerClock(unittest.TestCase):
    def test_vote_scope(self):
        v = Vote('B',4.,4.3,.4,.2,True)
        extra = [replace(v,source='A'),replace(v,source='C',available=5.),
                 replace(v,source='D',snapshot=2.),replace(v,snapshot=3.2,motion=.6),
                 replace(v,source='E',linked=False,motion=.1,image=None)]
        for inputs in ([v]+extra,list(reversed([v]+extra))):
            self.assertEqual(candidates('A','linked',4.,4.85,inputs),[.4])
            self.assertEqual(candidates('A','rays',4.,4.85,inputs),[.2])
            self.assertEqual(sorted(candidates('A','velocity',4.,4.85,inputs)),[.1,.4])

    def test_clock_consensus(self):
        v = Vote('B',4.,4.3,.4,.2,True)
        c = PeerClock('A','linked')
        self.assertEqual(c.update(4.,3.9,4.85,[v,v]),(3.9,1))
        with self.assertRaises(ValueError):
            c.update(4.,3.9,4.1,[])
        v = replace(v,snapshot=5.,available=5.2)
        matches = [v,replace(v,source='C'),replace(v,source='D',motion=-1.)]
        self.assertAlmostEqual(c.update(5.,4.9,5.85,matches)[0],4.5)
        self.assertAlmostEqual(c.update(6.,5.9,6.85,[])[0],5.5)
        self.assertAlmostEqual(c.update(8.,7.9,8.85,[])[0],7.9)

    def test_paired_simulation(self):
        name = 'cross_40_750'
        scene = draw(name,42,Path('.'),None)
        shared = packets(scene,name,42,'shared')
        fresh = packets(scene,name,42,'fresh')
        start,raw,_ = shared
        self.assertEqual(list(raw),list(fresh[1]))
        self.assertTrue(all(f.t==fresh[1][i][0].t and f.arrival==fresh[1][i][0].arrival
                            for i,(f,_) in raw.items()))
        self.assertTrue(any(f.point!=fresh[1][i][0].point for i,(f,_) in raw.items()))
        self.assertTrue(all(f.point==fresh[1][i][0].point for i,(f,_) in raw.items()
                            if scene[7][i]<start))
        refs = list(votes(scene,name,shared))
        self.assertTrue(any(v.linked and v.image is not None for v in refs))
        retimed,dt = adjust(scene,name,shared,'linked',refs)
        self.assertTrue(all(n==0 for _,n,_ in dt))
        for i,(f,_) in retimed.items():
            self.assertAlmostEqual(f.t,raw[i][0].t)
            self.assertGreaterEqual(f.arrival,scene[7][i]+SETTLE)
        # The visual ground truth is for audit only.
        stripped = (*scene[:3],[],None,*scene[5:])
        self.assertEqual(refs,list(votes(stripped,name,shared)))

    def test_bad_order(self):
        name = 'cross_40_750'
        scene = draw(name,42,Path('.'),None)
        _,raw,_ = packets(scene,name,42,'fresh')
        f = next(iter(raw.values()))[0]
        with self.assertRaises(ValueError):
            PeerTrack('B').push(f.t,f,None,f.arrival-.01)

    def test_groups(self):
        table = groups()
        self.assertEqual(len(table),4)
        for group in table:
            self.assertEqual(len(set(n.split('_')[-1] for n in group)),5)

    def test_first_agreement(self):
        def branch(sign=25.,delay=3.,identity='verified',early=0):
            row = [delay,early,identity,1<<RULES.index('joint'),[5.,sign,3.,40.]]
            return {'0':[],'25':[row]}
        a = branch()
        self.assertFalse(agreement(a,branch(-25.))['25'])
        self.assertFalse(agreement(a,branch(delay=6.))['25'])
        self.assertFalse(agreement(a,a,True)['25'])
        b = branch(21.,4.)
        out = agreement(a,b)['25'][0]
        self.assertEqual((out[0],out[4][1]),(4.,21.))
        altered = branch(21.,4.,'wrong',1)
        self.assertEqual(agreement(a,altered)['25'][0][3:],out[3:])
        stats = list(summarize([dict(profile='agree',rows=agreement(a,altered))],{}))
        record = next(r for r in stats if r['method']=='joint')
        self.assertEqual((record['raw'],record['signed'],record['identity_failed']),(1,0,1))
