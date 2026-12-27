import unittest

import numpy as np

from .freshness_trials import draw
from .tag_gap import Bridge,Observation,Release
from .tag_gap_results import summary
from .tag_gap_trials import FIRST,N,SHAPE,conditions,pipeline,stamps,design


class GapTests(unittest.TestCase):
    def test_causal_interpolation_releases_at_arrival(self):
        b = Bridge('linear')
        self.assertEqual(b.push(Observation(1,1.,1.1,.75)),[Release(1,1.1,.25)])
        self.assertEqual(b.push(Observation(2,2.,2.3,None)),[])
        self.assertEqual(b.advance(3.),[])
        self.assertEqual(b.push(Observation(3,3.,3.4,2.25)),
                         [Release(2,3.4,.50),Release(3,3.4,.75)])
        self.assertEqual(b.advance(6.),[])

    def test_expired_future_cannot_change_estimate(self):
        b = Bridge('linear')
        b.push(Observation(1,1.,1.1,.75))
        b.push(Observation(2,2.,2.2,None))
        output = b.push(Observation(3,3.,4.1,2.25))
        self.assertEqual(output[0],Release(2,4.,.25))
        self.assertEqual(output[1],Release(3,4.1,.75))
        with self.assertRaises(ValueError):
            b.advance(4.)
        with self.assertRaises(ValueError):
            b.push(Observation(3,3.,4.2,2.25))

    def test_unavailable_left_no_manufactured_lag(self):
        b = Bridge('wait_only')
        self.assertEqual(b.push(Observation(1,1.,1.1,None)),[])
        self.assertEqual(b.push(Observation(2,2.,2.5,1.5)),[Release(2,2.5,.5)])
        b = Bridge('carry')
        self.assertEqual(b.push(Observation(1,1.,1.1,None)),[])
        b.push(Observation(2,2.,2.5,1.5))
        self.assertEqual(b.push(Observation(3,3.,3.5,None)),[Release(3,3.5,.5)])
        self.assertEqual(b.push(Observation(8,8.,8.5,None)),[])

    def test_large_gap_guard_and_deadline(self):
        for method,n in (('guard',1),('nearest',2),('linear',2),('skip',1)):
            b = Bridge(method,1.)
            b.push(Observation(1,1.,1.25,.75))
            b.push(Observation(2,2.,2.25,None))
            self.assertEqual(len(b.push(Observation(3,3.,3.25,2.25))),n)
        b = Bridge('linear')
        b.push(Observation(1,1.,1.25,.75))
        self.assertEqual(b.push(Observation(2,2.,4.5,None)),[])
        self.assertEqual(b.advance(5.),[Release(2,4.85,.25)])

    def test_original_points_and_tags_untouched(self):
        name = 'cross_40_750'
        scene = draw(name,FIRST,None,None)
        case,_,data,selected,truth,args = next(conditions(scene,name,FIRST))
        saved = data['point'].copy()
        stamps_in = stamps(*args,'missing')
        filtered,series = pipeline(selected,data,truth,stamps_in,'skip')
        self.assertEqual(set(filtered),{i for i in selected if stamps_in[truth[i]] is not None})
        self.assertTrue(all(filtered[i]==selected[i] for i in filtered))
        np.testing.assert_array_equal(data['point'],saved)
        np.testing.assert_array_equal(data['velocity'],series['velocity'])

    def test_paired_uncertainty(self):
        batch = np.zeros((N,*SHAPE))
        for i in range(N):
            size,_ = design(FIRST+i)
            batch[i,:,:,0,1] = [1.,1.,0.,3.,size,size,40.,2.]
        gen = summary(batch)
        out = next(gen)
        self.assertEqual(out['paired_pct'],50.)
        self.assertEqual(out['paired_hold_pp'],50.)
        self.assertEqual(out['paired_hold_se'],0.)
        self.assertEqual(out['first_by6_pct'],50.)
        with self.assertRaises(ValueError):
            list(summary(batch[:-1]))
