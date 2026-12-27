from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .freshness import Fix
from .freshness_trials import draw
from .scan_repeat import confirm
from .revision_trials import clips,sample as reference
from .split_scan import FIELDS,candidates,search
from .split_scan_model import prepare,first_pass,scores,SCREENS,LEVELS
from .split_scan_results import evaluate
from .split_scan_stream import replay,validate,select
from .split_scan_trials import META,WIDTH,CASES,SIGNS,conditions,encode,decode,sample
from .twin_stream import demo


def straight():
    t = np.arange(9.)
    v = np.tile([40.,0.,0.],(len(t),1))
    p = np.array([0.,1000.,80.])+t[:,None]*v
    return t,p,v


def mock_model():
    def model(n):
        return dict(mean=[0.]*n,sd=[1.]*n,intercept=0.,coef=[0.]*n)
    return dict(kinematic=model(21),camera=model(30),hit=model(30))


class ScanTests(unittest.TestCase):
    def test_repetition_requires_distinct_compatible_releases(self):
        x = np.zeros((9,len(FIELDS)))
        x[:,FIELDS.index('distance')] = [30.,30.,31.,-30.,65.,31.,32.,30.,32.]
        x[:,FIELDS.index('sigma')] = 4.
        times = np.array([0.,0.,1.,.2,.2,3.,0.,0.,1.])
        lengths = np.array([6,0,3])
        bank = {'model':np.arange(1.,10.)}
        result = confirm(x,lengths,times,bank)['model']
        self.assertEqual(np.flatnonzero(np.isfinite(result)).tolist(),[2,8])
        self.assertEqual(result[2],2.)
        self.assertEqual(result[8],8.)
        before = confirm(x[:4],np.array([4]),times[:4],{'model':bank['model'][:4]})
        np.testing.assert_array_equal(before['model'],result[:4])
        with self.assertRaises(ValueError):
            confirm(x,lengths,-times,bank)

    def test_replay_causality_and_validation(self):
        spec = dict(version=1,fields=list(FIELDS),weights=mock_model(),levels=list(LEVELS),
                    cut={m:[-9.,-10.,-11.] for m in SCREENS})
        data = demo('diamond','combined')
        event = replay(data,'DEMO',spec)
        self.assertIsNotNone(event)
        prefix = [e for e in data if e['arrival_s']<=event['emitted_s']]
        self.assertEqual(replay(prefix,'DEMO',spec),event)
        self.assertLessEqual(event['decision_s'],event['emitted_s'])
        self.assertIsNone(replay([e for e in data if e['kind']!='frame'],'DEMO',spec))
        with self.assertRaises(ValueError):
            validate(dict(spec,fields=list(META)+list(FIELDS)))
        with self.assertRaises(ValueError):
            validate(dict(spec,cut=dict(spec['cut'],both=[2.,1.,3.])))
        with self.assertRaises(ValueError):
            validate(dict(spec,weights=dict(spec['weights'],camera=mock_model()['kinematic'])))

    def test_select_uses_first_qualifying_candidate(self):
        a = dict.fromkeys(FIELDS,1.)
        a.update(distance=40.,speed=40.,sigma=4.,extra=0.)
        b = dict(a,distance=-60.,extra=7.)
        spec = dict(weights=mock_model(),cut={'both':[3.,2.,1.]})
        self.assertEqual(select([a,b],spec,'both',.02)['along_m'],40.)
        self.assertEqual(select([a,b],spec,'both',.005)['along_m'],-60.)
        self.assertIsNone(select([],spec,'both',.02))

    def test_separated_and_coincident(self):
        t,p,v = straight()
        p[3:,0] += 40.
        p[5:,0] -= 25.
        a,b,c = search(t,p,v)
        self.assertEqual((b['pre'],c['pre']),(3,5))
        self.assertAlmostEqual(b['distance'],40.)
        self.assertAlmostEqual(c['distance'],-25.)
        self.assertAlmostEqual(c['scatter'],0.)
        self.assertLess(b['other'],0.)
        p[3:5,0] -= 25.
        single, = search(t,p,v)
        self.assertAlmostEqual(single['distance'],15.)
        self.assertEqual(single['extra'],0.)
        p[3:,0] -= 15.
        self.assertEqual(search(t,p,v),[])

    def test_translations_and_rejections(self):
        t,p,v = straight()
        p[3:,0] += 36.
        a, = search(t,p,v)
        b, = search(t+1234.,p+1e5,v)
        self.assertEqual(a,b)
        self.assertEqual(search(t*4.,p,v),[])
        self.assertEqual(search(t,p,v*0.),[])
        with self.assertRaises(ValueError):
            search(t,p,np.full_like(v,np.nan))

    def test_linked_support(self):
        t,p,v = straight()
        q = np.array([1.,0.,0.])-p*p[:,0:1]/np.sum(p*p,axis=1,keepdims=True)
        lever = np.linalg.norm(q,axis=1)
        rays = deque(zip(t,q/lever[:,None],lever))
        p[4:,0] -= 30.
        key = ((1,7,(0.,0.,0.)),0.)
        buffer = deque((Fix(s,s+.1,tuple(x),.6,tuple(y)),key,None) for s,x,y in zip(t,p,v))
        a, = candidates(buffer,rays)
        self.assertGreater(a['path_gain'],1.)
        self.assertGreater(a['change'],1.)
        self.assertEqual(a['alignment'],1.)
        self.assertEqual(set(a),set(FIELDS))
        rays[-2] = None
        self.assertEqual(candidates(buffer,rays),[])
        with self.assertRaises(ValueError):
            candidates(buffer,[])

    def test_replay_reference_matches(self):
        name,seed = 'cross_40_750',806004
        scene = draw(name,seed,None,None)
        case,switch,data,selected,truth,_ = next(conditions(scene,name,seed))
        a = sample(scene,data,selected,truth,switch,40.)
        ref = reference(scene,data,selected,truth,switch,40.,case,seed,name)
        for matrix,sign in zip(a,SIGNS,strict=True):
            hits = matrix[matrix[:,META.index('reference')]>0.]
            e = ref[str(sign)]
            self.assertEqual(bool(len(hits)),bool(e))
            if e:
                self.assertAlmostEqual(float(hits[0,4]),e['first']['estimate'],places=4)
                self.assertAlmostEqual(float(hits[0,0]),e['delay'],places=4)
                self.assertEqual(bool(hits[0,2]),e['verified'])

    def test_archive_silent_and_corrupt(self):
        batch = [np.empty((0,WIDTH),dtype='<f4') for _ in range(len(clips('train'))*len(CASES)*3)]
        batch[2] = np.zeros((2,WIDTH),dtype='<f4')
        with TemporaryDirectory() as folder:
            path = Path(folder)/'batch.gz'
            path.write_bytes(encode(2,batch))
            result = decode(path,2,'train')
            self.assertEqual([len(a) for a in result],[len(a) for a in batch])
            with self.assertRaises(ValueError):
                decode(path,1,'train')

    def test_score_schema_and_threshold_order(self):
        row = dict.fromkeys(FIELDS,1.)
        row.update(distance=30.,sigma=4.,speed=40.,extra=0.)
        a = np.array([[row[k] for k in FIELDS]])
        results = scores(a,mock_model())
        self.assertEqual(set(results),set(SCREENS))
        self.assertEqual(results['one'][0],0.)
        with self.assertRaises(ValueError):
            prepare(np.zeros((1,WIDTH)))
        b = a.copy()
        b[:,FIELDS.index('alignment')] = 0.
        self.assertTrue(all(v[0]==-np.inf for v in scores(b,mock_model()).values()))
        np.testing.assert_array_equal(first_pass(np.array([.1,.5,.9,.1]),np.array([0,3,1]),.4),
                                      [4,1,4])

    def test_misses_controls_direction_and_time(self):
        a = np.zeros((4,WIDTH))
        a[:,2] = 1
        a[2,1] = 1
        a[:,len(META)] = [40.,-40.,40.,40.]
        lengths = np.array([0,1,1,0,1,1])
        idx = first_pass(np.ones(4),lengths,.5)
        r = evaluate(a,lengths,np.array([40.,-40.,40.,-40.]),idx)
        self.assertEqual(r['within5'].tolist(),[2,0])
        self.assertEqual(r['early'].tolist(),[0,1])
        self.assertEqual(r['wrong'].tolist(),[0,1])
        r = evaluate(a,np.array([1,1,1]),np.array([0.,40.,-40.,0.]),np.array([0,1,2]))
        self.assertEqual(r['false'].tolist(),[True])
        self.assertEqual(r['paired'].tolist(),[0])
