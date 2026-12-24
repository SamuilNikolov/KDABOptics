"""Physical identifiability, causal boundaries and score isolation."""
from dataclasses import replace
from pathlib import Path
import unittest

from .freshness import Fix
from .freshness_trials import draw
from .gateway_fit import Sample,compare,contrasts,terms_at
from .gateway_trials import decide,retime,select,timed
from .latency_bank import RULES
from .peer_trials import packets


def samples(source,speed,seconds=0.,distance=0.,linked=True):
    result = []
    for t in range(13):
        change = (speed*seconds+distance) if t>=6 else 0.
        f = Fix(t,t+.1,(speed*t-change,0.,0.),.6,(speed,0.,0.))
        result.append(Sample(source,t,t+.2,f,linked))
    return result


def panel(speeds=(20.,35.,65.,78.),**kwargs):
    return {str(i):samples(str(i),speed,**kwargs) for i,speed in enumerate(speeds)}


def opinion(tracks,now=10.):
    return compare(terms_at('A',tracks,now),now)


class TestGateway(unittest.TestCase):
    def test_profile(self):
        for lag in (.45,-.45):
            tracks = panel(seconds=lag)
            a = opinion(tracks)
            self.assertEqual(a.kind,'time')
            self.assertAlmostEqual(a.lag_s,lag)
            self.assertEqual((a.after,a.through),(5.,6.))
            self.assertAlmostEqual(a.scatter,0.,places=7)
            distance = opinion(panel(distance=lag*45))
            self.assertEqual(distance.kind,'distance')
            self.assertAlmostEqual(distance.shortfall_m,lag*45)
            signals = decide('A',{k:timed(v) for k,v in tracks.items()})
            self.assertGreater(signals['persistent'].available,signals['linked'].available)

    def test_identical_speeds(self):
        same = [50.]*4
        a = panel(same,seconds=.5)
        b = panel(same,distance=25.)
        self.assertEqual(a,b)
        self.assertEqual(opinion(a).kind,'ambiguous')
        self.assertFalse(decide('A',{k:timed(v) for k,v in a.items()}))
        self.assertEqual(opinion(panel()).kind,'quiet')

    def test_need_references_and_links(self):
        self.assertIsNone(opinion(panel([25.,75.],seconds=.5)))
        terms = terms_at('A',panel(seconds=.5,linked=False),10.)
        self.assertEqual(compare(terms,10.).kind,'time')
        self.assertIsNone(compare(terms,10.,2))
        with self.assertRaises(ValueError):
            compare(terms+terms,10.)

    def test_stale_noisy_or_future(self):
        a = panel(seconds=.5)
        known = opinion(a)
        a['A'] = samples('A',45.,distance=-40.)
        self.assertEqual(opinion(a),known)
        for k,v in a.items():
            v[11] = replace(v[11],fix=replace(v[11].fix,point=(500.,0.,0.)))
        self.assertEqual(opinion(a),known)
        self.assertIsNone(opinion(a,20.))
        with self.assertRaises(ValueError):
            terms_at('A',{'bad':a['A']},10.)
        with self.assertRaises(ValueError):
            contrasts([replace(a['0'][2],available=-5.)])

    def test_reanalysis_keeps_report_content(self):
        name = 'cross_70_750'
        scene = draw(name,51,Path('.'),None)
        trace = packets(scene,name,51,'fresh')
        self.assertFalse(retime(scene,trace,None))
        for seconds in [-.4,.4]:
            d = opinion(panel(seconds=seconds))
            corrected = retime(scene,trace,d)
            self.assertTrue(corrected)
            for i,(f,states) in corrected.items():
                stamp = float(scene[7][i])
                before = trace[1][i][0]
                age = abs(seconds) if (stamp>=d.boundary)==(seconds>0) else 0.
                self.assertAlmostEqual(f.t,before.t-age)
                self.assertEqual(f,replace(before,t=f.t))
                self.assertIs(states,trace[1][i][1])
            trimmed = retime(scene,trace,d,True)
            self.assertTrue(all(not d.after<scene[7][i]<=d.through for i in trimmed))

    def test_embargo_and_identity(self):
        flag = 1<<RULES.index('joint')
        a = {25:[[1.5,0,'verified',flag,[5.,25.]]]}
        b = {25:[[2.,0,'verified',flag,[4.,20.]]]}
        out = select(a,b,'agreement',4.)['25'][0]
        self.assertEqual(out[0],4.)
        a[25][0][2] = 'unknown'
        revised = select(a,b,'agreement',4.)['25'][0]
        self.assertEqual(revised[3:],out[3:])
        self.assertEqual(revised[2],'unknown')
        b[25][0][4][1] = -20.
        self.assertFalse(select(a,b,'agreement',4.)['25'])
