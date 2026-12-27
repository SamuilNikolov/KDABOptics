import gzip
from hashlib import sha256
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .rebound import FIELDS,FEATURES,POLICIES,age_bank,fit,prefixes
from .rebound_cache import compress,unpack
from .rebound_model import MODEL,features,scores,validate
from .rebound_results import evaluate,slices
from .rebound_trials import (META,SETS,CASES,SIGNS,WIDTH,OFFSETS,SIZES,clips,
                             decode,design,encode,splice)


def track(size,lag):
    t = np.arange(12.)
    x = np.zeros((12,len(FIELDS)))
    x[:,0],x[0,1] = 1.,1.
    x[:,2],x[:,9] = t,t
    x[:,3],x[:,4] = 40*t+size*(t>=4)-40*lag,1000.
    x[:,6] = 40.
    q = np.column_stack((np.full(12,1000.),-40*t,np.zeros(12)))
    q /= np.linalg.norm(q,axis=1)[:,None]
    x[:,10:13],x[:,13] = q,q[:,0]
    return x


class ReboundTests(unittest.TestCase):
    def test_constant_speed_equivalence(self):
        t = np.arange(12.)
        # These have exactly the same reports and exposures. No estimator
        # can tell a sustained timing error from this spatial change.
        np.testing.assert_equal(track(-24.,0.),track(0.,.6*(t>=4)))
        plain,brief,mixed = fit(track(-24.,0.))
        self.assertLess(plain[0],-20.)
        self.assertGreater(plain[1],brief[1])
        self.assertGreater(brief[1],mixed[1])

    def test_temporary_age_and_persistent_change(self):
        t = np.arange(12.)
        lag = .6*((t>=4)&(t<8))
        result = fit(track(0.,lag))
        self.assertLess(result[1,1],0.)
        self.assertGreater(result[0,1],6.)
        self.assertAlmostEqual(fit(track(25.,lag))[1,0],25.,delta=4.)
        bank,groups = age_bank(t,np.full(12,40.))
        self.assertTrue(np.any(np.all(np.isclose(bank[groups==1],np.diff(-40.*lag)),axis=1)))

    def test_clock_origin_and_future_invariance(self):
        a = track(40.,0.)
        b = a.copy()
        b[:,[2,9]] += 12345.
        np.testing.assert_allclose(fit(a),fit(b))
        series = dict(prefixes(a))
        b[9:,3] -= 25.
        for i,value in prefixes(b):
            if i<9:
                np.testing.assert_allclose(value,series[i])
        b[6,1] = 1.
        self.assertEqual(list(dict(prefixes(b))),[4,5,10,11])
        with self.assertRaises(ValueError):
            fit(b)
        with self.assertRaises(ValueError):
            fit(np.column_stack((np.ones((len(a),len(META))),a)))

    def test_ignores_ineligible_prefixes(self):
        x = track(-25.,0.)
        x[:,6] = 1.
        self.assertIsNone(fit(x))
        x = track(-25.,0.)
        x[5,11] = 0.
        with self.assertRaises(ValueError):
            fit(x)
        z = fit(track(40.,0.))[None]
        self.assertTrue(features(z)[1].all())
        for key in ('gain','aligned','leverage','uncertainty'):
            a = z.copy()
            a[:,:,FEATURES.index(key)] = 0.
            self.assertFalse(features(a)[1].any())

    def test_splice(self):
        base = dict(pulse=np.arange(3.),point=np.ones((3,3)),axis=np.eye(3),velocity=np.eye(3))
        alt = dict(base,point=-base['point'])
        np.testing.assert_equal(splice(base,alt,np.array([False,True,False]))['point'][:,0],
                                [1.,-1.,1.])
        with self.assertRaises(ValueError):
            splice(base,dict(alt,pulse=np.arange(1.,4.)),np.ones(3,bool))

    def test_cache_preserves_silence_and_independent_reference(self):
        seed = SETS['dev'][1]
        arms = [np.zeros((0,WIDTH))]*(len(clips('train'))*len(CASES)*len(SIGNS))
        a = np.zeros((12,WIDTH))
        a[:,len(META):] = track(25.,0.)
        a[0,META.index('reference')] = 1.
        arms[1] = a
        with TemporaryDirectory() as d:
            p = Path(d)/'a.gz'
            p.write_bytes(encode(seed,arms))
            batch = decode(p,seed,'train')
            np.testing.assert_equal(batch[1],a)
            raw = compress(batch)
            p.write_bytes(gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw))
            ns,x = unpack(p,seed,'train')
            self.assertEqual(ns[:3].tolist(),[0,9,0])
            self.assertEqual(x[0,META.index('reference')],1.)
            self.assertFalse(x[0,len(META):].any())
            with self.assertRaises(ValueError):
                unpack(p,seed+1,'train')

    def test_paired_signs_and_control_veto(self):
        meta = np.zeros((3,len(META)))
        meta[:,META.index('verified')] = 1.
        ns = np.array([0,1,1,1,0,0])
        truth = np.array([15.,-15.,0.])
        out = evaluate(meta,ns,truth,np.array([3,0,1,2,3,3]),truth)
        self.assertEqual(out['ahead'].tolist(),[True,False])
        self.assertEqual(out['behind'].tolist(),[True,False])
        self.assertEqual(out['false'].tolist(),[False,True])
        out = evaluate(meta,np.array([1,1,1]),np.roll(truth,1),np.arange(3),np.roll(truth,1))
        self.assertEqual(out['within5'].tolist(),[0])

    def test_frozen(self):
        spec = validate(json.loads(MODEL.read_text()))
        z = fit(track(40.,0.))[None]
        for v,d in scores(z,spec['weights']).values():
            self.assertTrue(np.isfinite(v).all())
            self.assertGreater(d[0],0.)
        with self.assertRaises(ValueError):
            validate(dict(spec,policies=list(reversed(POLICIES))))

    def test_complete_blocks(self):
        for part,(_,start,n) in SETS.items():
            for i in range(start,start+n,12):
                self.assertCountEqual([design(part,j) for j in range(i,i+12)],
                                      list(itertools.product(SIZES,OFFSETS)))
        for case,m,dt,mask in slices():
            self.assertIn(case,CASES)
            self.assertEqual(mask.sum(),300 if m!='all' else 400 if dt!='all' else 1200)
            self.assertEqual(len(np.unique(mask.reshape(10,-1).sum(1))),1)
