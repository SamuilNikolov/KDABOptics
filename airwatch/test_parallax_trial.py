import unittest

import numpy as np

from .paired_bearings import Bearing
from .parallax_trial import EYE,Scene,choose,evaluate,unit,validate


def controlled():
    p = EYE+np.array([-800.,100.,35.])
    return Scene('A',p,p+[.1,1.2,.01],[(unit(p-EYE),5.)],['A'],dict(range_m=807.))


class ParallaxTests(unittest.TestCase):
    def test_one_or_no_camera_pair(self):
        p = np.array([0.,1000.,0.])
        a = Bearing([0.]*3,unit(p),.02)
        b = Bearing([50.,0.,0.],unit(p-[50.,0.,0.]),.02)
        wrong = Bearing([0.]*3,unit(p+[0.,0.,200.]),.02)
        result = choose([(wrong,300.),(a,200.)],b)
        self.assertEqual(result['unique'][0],1)
        self.assertEqual(result['widest'][1]['status'],'inconsistent')
        self.assertEqual(choose([(a,3.),(a,4.)],b)['unique'][1]['status'],'ambiguous')
        self.assertEqual(choose([],b)['unique'][1]['status'],'absent')

    def test_conditional_bounds_and_audit(self):
        spec = dict(actor='A',phase='exit',seed=0)
        trial = evaluate(controlled(),spec,True)
        validate(spec,trial)
        self.assertEqual(len(trial['rows']),108)
        for row in trial['rows']:
            if row['profile']=='tight' and row['metres']==.5:
                # Even finite limits can be many kilometres wide.
                self.assertEqual(row['results']['unique']['signs'][:3],[0,0,0])
        row = next(x for x in trial['rows'] if x['profile']=='standard' and x['metres']==100)
        for v in row['results'].values():
            v['signs'][0] = 5
        with self.assertRaises(ValueError):
            validate(spec,trial)

    def test_held_out_identity_never_selects_the_ray(self):
        spec = dict(clip='X',frame=150,seed=2)
        scene = controlled()
        before = evaluate(scene,spec,False)
        scene.references[0] = 'B'
        after = evaluate(scene,spec,False)
        validate(spec,after)
        for l,r in zip(before['rows'],after['rows'],strict=True):
            for method,value in l['results'].items():
                if 'link' in value:
                    self.assertEqual(dict(value,link='wrong'),r['results'][method])
                else:
                    self.assertEqual(value,r['results'][method])
