import unittest
import numpy as np

from .historical_pair import Historical
from .historical_trials import audit,validate,CASES
from .integrity import Link


def obs(track=1,eye=(0.,0.,0.)):
    return dict(track=track,eye_enu=eye,ray_enu=(0.,1.,0.))


class ProvisionalTests(unittest.TestCase):
    def test_never_acquire_without_lock(self):
        h = Historical()
        with self.assertRaises(ValueError):
            h.push(0,.1,.11,obs(),np.ones(3),Link(.1,'A',.1,2),'unique')
        self.assertIsNone(h.push(1,.3,.31,None,None,None,'none').packet.epoch)

    def test_competition_cannot_refresh(self):
        h = Historical()
        lock = Link(.1,'A',.1,4)
        for i,support in enumerate(('unique','unique','competing','history_only')):
            link = h.push(i,i*.2,i*.2+.01,obs(),np.ones(3),lock,support)
        self.assertEqual((link.unique,link.left),(2,0))
        self.assertAlmostEqual(link.age,.4)
        self.assertAlmostEqual(link.competed,.2)
        self.assertEqual(lock.packet,.1)
        changed = h.push(4,.8,.81,obs(),np.ones(3),Link(.1,'A',.1,4),'competing')
        self.assertIsNone(changed.age)
        self.assertNotEqual(link.packet.epoch,changed.packet.epoch)
        for i,o in enumerate((obs(2),obs(2,(2.,3.,4.))),5):
            self.assertEqual(h.push(i,i*.2,i*.2+.01,o,np.ones(3),lock,'unique').unique,1)
        h.push(7,1.4,1.41,None,None,None,'none')
        self.assertIsNone(h.push(8,1.6,1.61,obs(2,(2.,3.,4.)),np.ones(3),lock,'history_only').age)

    def test_bridge_is_a_scoring_step(self):
        frames = [dict(t=0.,observations=[obs()]),dict(t=7.05,observations=[obs()])]
        clip = dict(optical=frames,targets=[['A'],['A']],actor='A')
        state = [np.array([0.,7.04])]*2+[np.zeros((2,3))]*2+[np.array([[0.,1.,0.]]*2),
                    np.array([[1.,0.,0.]]*2)]
        d = np.array([[0.,0.,0.],[25.,0.,0.]])
        h,lock = Historical(),Link(0.,'A',0.,4)
        a = h.push(0,0.,0.,obs(),np.ones(3),lock,'unique')
        b = h.push(1,7.04,7.05,obs(),np.ones(3),lock,'competing')
        x = dict(right_up_m=[25.,0.],source='jump')
        history = [(a,False,None,None),(b,True,x,dict(status='insufficient_history'))]
        r = audit(clip,state,d,'side25',history)
        self.assertEqual(r['first']['quality'],'unknown')
        self.assertTrue(r['first']['provisional'])
        clip['targets'][1] = ['B']
        wrong = audit(clip,state,d,'side25',history)
        self.assertEqual(wrong['first']['quality'],'wrong')
        rows = {k:dict(early=False,ready=False,conflicts=0,first=None) for k in CASES}
        rows['side25'] = wrong
        validate(None,rows)
        wrong['first']['provisional'] = False
        with self.assertRaises(ValueError):
            validate(None,rows)
