import unittest

import numpy as np

from . import stereo_acquisition as ac
from .test_pixel_pair import FakeLens, detection


def cameras(taxi=None,stop=480):
    def frame(s):
        rows=[dict(detection([1000.+s,0.,0.]),track=1)]
        if taxi is not None:
            rows.append(dict(detection([1000.+taxi*s/30.,0.,150.]),track=2))
        return dict(slot=s,detections=rows)
    return [(FakeLens([0,y,0]),[],dict(samples=[frame(i) for i in range(stop)]))
            for y in (0,250)]


def scenario(case,**kwargs):
    return [ac.treatment(c,case,i) for i,c in enumerate(cameras(**kwargs))]


class Acquisition(unittest.TestCase):
    def test_unchanged_fixed(self):
        for case in ac.CASES:
            a,b=scenario(case)
            key=ac.opening(a,b)
            end,result,_=ac.estimate(a,b,'fixed')
            self.assertEqual(end,60 if key else None)
            self.assertEqual(result,ac.lock(a,b,key))

    def test_retries(self):
        for case,slot in [('late_a',75),('late_both',90)]:
            a,b=scenario(case)
            self.assertEqual(ac.acquire(a,b,'fixed'),(None,None))
            end,tracks,(_,_,ok,_)=ac.estimate(a,b,'retry')
            self.assertEqual(slot,end)
            self.assertEqual(tracks[1][1][0][0],slot/30.)
            self.assertFalse(ok[ac.px.pair.replay.QUERIES<slot/30.+1.].any())
        a,b=[ac.window(c,151,480) for c in cameras()]
        for mode in ac.MODES:
            self.assertEqual(ac.acquire(a,b,mode),(None,None))

    def test_buffer_never_backdates(self):
        a,b=scenario('late_both')
        end,_,(xyz,v,ok,spans)=ac.estimate(a,b,'buffer')
        self.assertEqual(end,90)
        before=ac.px.pair.replay.QUERIES<3.
        self.assertFalse(ok[before].any())
        self.assertTrue(np.isnan(xyz[before]).all() and np.isnan(v[before]).all())
        self.assertFalse(spans[before].any())
        idx=np.flatnonzero(ok)[0]
        self.assertEqual(ac.px.pair.replay.QUERIES[idx],3.)
        np.testing.assert_allclose(xyz[idx],[1090.,0.,0.],atol=.001)
        self.assertFalse(spans[idx,31:].any())

    def test_ambiguity(self):
        fast=cameras(taxi=30.)
        slow=cameras(taxi=7.)
        self.assertEqual(ac.acquire(*slow,'buffer'),(None,None))
        self.assertEqual(ac.acquire(*slow,'moving'),(60,(1,1)))
        self.assertEqual(ac.acquire(*fast,'moving'),(None,None))
        self.assertEqual(ac.acquire(*cameras(taxi=7.,stop=60),'moving'),(60,(1,1)))

    def test_stress_is_per_eye(self):
        a,b=scenario('loss')
        slots=lambda c:[s['slot'] for s in c[2]['samples']]
        self.assertNotEqual(slots(a),slots(b))
        self.assertEqual(slots(a),slots(scenario('loss')[0]))
        self.assertEqual(list(map(lambda c:len(slots(c)),scenario('gap_b'))),[480,456])

    def test_no_rebind(self):
        for mode in ac.MODES:
            end,(_,linked),(_,_,ok,_)=ac.estimate(*scenario('restart_a'),mode)
            self.assertEqual(end,60)
            self.assertLess(linked[1][-1][0],9.)
            self.assertFalse(ok[ac.px.pair.replay.QUERIES>=9.1].any())

    def test_invalid(self):
        left,right=cameras()
        with self.assertRaises(ValueError):
            ac.acquire(left,right,'wrong')
        with self.assertRaises(ValueError):
            ac.treatment(left,'wrong',1)
        left[2]['samples'][0]['detections']*=2
        with self.assertRaises(ValueError):
            ac.treatment(left,'intact',0)
        right[2]['samples'].reverse()
        with self.assertRaises(ValueError):
            ac.treatment(right,'intact',0)
