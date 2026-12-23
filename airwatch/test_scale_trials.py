import unittest
import numpy as np

from .scale_trials import (Fleet,prior,TAG,profiles,station,validate,assess,compare)


class ScaleStationTests(unittest.TestCase):
    def test_same_policy_and_unchanged_reset_history(self):
        spec = list(prior.tasks())[-1]
        _,all_scenes = prior.prepare(Fleet(),spec,TAG,'development')
        scenes = profiles(spec,all_scenes)
        s = scenes['reset_switch']
        np.testing.assert_array_equal(s.noise[s.t<0],scenes['nominal'].noise[s.t<0])
        np.testing.assert_array_equal(s.noise[s.t>=0],scenes['reset6'].noise[s.t>=0])
        for name in ('reset_switch','nominal','quick','tail6'):
            s = scenes[name]
            d = prior.spatial(s,spec['sign'])
            x = prior.inputs(s,d,200)
            orig = prior.assess(s,d,*prior.estimate(x))
            data = assess(s,d,compare(x.stamps,x.rays,x.reports))
            for k,m in [('none','angle60'),('strict5','strict5'),('cautious14','cautious14')]:
                for field in ('time','early','aligned','error'):
                    self.assertEqual(data['original_'+k][field],orig[m][field])

    def test_no_new_response_by_suppression(self):
        spec = next(prior.tasks())
        row = station(Fleet(),spec)
        validate(spec,row)
        a = row['profiles']['nominal']['0']['guard8_none']
        i = next(i for i,t in enumerate(a['time']) if t is not None)
        a['branch'][i] = 3
        with self.assertRaises(ValueError):
            validate(spec,row)
