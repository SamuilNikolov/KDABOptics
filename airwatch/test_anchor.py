import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from . import anchor_trials as study
from .anchor_floor import MODEL,components,lower,pack,projection,validate
from .anchor_results import geometry_groups
from .rebound import FEATURES,POLICIES
from .test_rebound import track


def empty(n):
    return np.zeros((n,len(POLICIES),len(FEATURES)))


class AnchorTests(unittest.TestCase):
    def test_only_controls_define_geometry(self):
        rows = track(15.,0.)
        rows[:,13] = .95
        rows[[2,5,8],13] = [.1,.12,.18]
        ns = np.array([0,1,1,1,1,1,1,1,1,1,1,2])
        bands = geometry_groups(rows,ns)
        np.testing.assert_equal(np.array(list(bands.values())),np.eye(4,dtype=bool))

    def test_geometry_exposure_and_origin(self):
        rows = track(30.,0.)
        rows[:,2] -= .02
        rows[:,3] -= .8
        direct,sigma,v,valid = projection(rows)
        np.testing.assert_allclose(direct[4:],30.)
        np.testing.assert_allclose(direct[:4],0.,atol=1.e-8)
        self.assertTrue(valid.all())
        self.assertTrue((sigma>3.).all())
        rows[:,[2,9]] += 20000.
        np.testing.assert_allclose(projection(rows)[0],direct,atol=1.e-8)
        rows[0,13] = .01
        with self.assertRaises(ValueError):
            projection(rows)

    def test_radial_and_missing_and_late(self):
        rows = track(20.,0.)
        rows[0,:] = 0.
        rows[1,10:13] = [0.,-1.,0.]
        rows[1,13] = 0.
        rows[2,9] += .3
        direct,sigma,v,active = projection(rows)
        self.assertFalse(active[:3].any())
        self.assertTrue(np.isfinite(direct).all())

    def test_pair_stops_at_new_history_or_link(self):
        rows = track(35.,0.)
        rows[8,1] = 1.
        q = pack(rows,empty(12),np.array([0,6,0,6]))
        self.assertEqual(np.flatnonzero(~q['paired']).tolist(),[0,6,8])
        prefix = pack(rows[:7],empty(7),np.array([0,6,0,1]))
        for name in ('fit','joint'):
            np.testing.assert_allclose(prefix[name],q[name][:7])

    def test_no_future_credit_for_reverse(self):
        a = np.zeros((3,len(study.parent.META)+len(study.parent.FIELDS)))
        a[:,len(study.parent.META):] = track(25.,0.)[:3]
        dt = np.array([-1.,.5,3.5])
        a[:,1] = dt<0.
        shift = study.shape.profile(dt,'reverse')*30.
        out = study.extract(a,{0.:0,1.:1,2.:2},dt,shift)
        np.testing.assert_equal(out[:,study.META.index('low')],[0.,0.,-30.])
        np.testing.assert_equal(out[:,study.META.index('high')],[0.,30.,30.])
        with self.assertRaises(ValueError):
            study.extract(a,{0.:1,1.:1,2.:2},dt,shift)

    def test_archive_and_partition(self):
        role,seed,_ = study.SETS['dev']
        count = len(study.clips(role))*len(study.CASES)*3
        arms = [np.zeros((0,study.WIDTH))]*count
        arms[-1] = np.ones((3,study.WIDTH))
        with TemporaryDirectory() as root:
            path = Path(root)/'a.gz'
            path.write_bytes(study.encode(seed,arms))
            ns,a = study.unpack(path,seed,role)
            np.testing.assert_equal(a,arms[-1])
            self.assertEqual(ns.sum(),3)
            with self.assertRaises(ValueError):
                study.unpack(path,seed+1,role)
        with self.assertRaises(ValueError):
            study.design('dev',seed,study.clips('test')[0])

    def test_signed_allowance_and_frozen_parameters(self):
        spec = validate(json.loads(MODEL.read_text()))
        rows = np.vstack((track(60.,0.),track(-60.,0.)))
        q = pack(rows,empty(24),np.array([12,12]))
        bank = components(q,spec['weights'])
        d = lower(bank['one_sided'],0.)
        self.assertAlmostEqual(d[6],60.)
        self.assertAlmostEqual(d[18],-6.)
        self.assertFalse(lower(bank['linked'],0.).any())
        with self.assertRaises(ValueError):
            validate(dict(spec,fields=[]))
