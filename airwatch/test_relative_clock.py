import json
import unittest

import numpy as np

from . import relative_clock as model
from . import relative_trials as study
from .relative_results import first


def track(n=8,shift=45.,delay=.9):
    # A side-facing fixed camera 1 km north of the track.
    t = np.arange(n,dtype=float)
    event = t>=3.
    sample = t-.25-delay*event
    rows = np.zeros((n,14))
    rows[:,0] = 1.
    rows[:,2] = rows[:,9] = t
    rows[:,3] = sample*50.+shift*event
    rows[:,4] = 1000.
    rows[:,6] = 50.
    q = np.column_stack((1000.*np.ones(n),-t*50.,np.zeros(n)))
    q /= np.linalg.norm(q,axis=1)[:,None]
    rows[:,10:13] = q
    rows[:,13] = q[:,0]
    return rows,sample


class RelativeTests(unittest.TestCase):
    def test_simulated_payload_timing(self):
        pulse = np.arange(15.)
        first = study.simulate(pulse,pulse-.25,6.,0.,'example',54)
        other = study.simulate(pulse,pulse-.25-.9*(pulse>=6.),6.,0.,'example',54)
        col = study.CLOCKS.index
        np.testing.assert_allclose(first[:,col('pulse')],other[:,col('pulse')])
        np.testing.assert_allclose(first[:,col('standard')]-other[:,col('standard')],
                                   .9*(pulse>=6.),atol=1.e-10)
        np.testing.assert_allclose(first[:,col('aligned')],other[:,col('standard')])
        self.assertTrue(np.array_equal(np.isnan(first),np.isnan(other)))

    def test_forward_cancellation_and_clock_ambiguity(self):
        rows,tag = track()
        quiet,normal = track(shift=0.,delay=0.)
        np.testing.assert_allclose(rows,quiet,atol=1.e-10)
        ns = np.array([len(rows)])
        for size,end,d,r,*_ in model.windows(rows,ns,tag):
            j = np.flatnonzero(end==2+size)[0]
            self.assertAlmostEqual(d[j],45.)
            self.assertAlmostEqual(r[j],45.)
        for size,end,d,r,*_ in model.windows(rows,ns,normal):
            np.testing.assert_allclose(d,0.,atol=1.e-9)
            np.testing.assert_allclose(r,0.,atol=1.e-9)

    def test_no_future_or_absolute_epoch(self):
        rows,tag = track(shift=-44.)
        tag[6:] += 2.
        weights = model.validate(json.loads(model.MODEL.read_text()))['weights']
        short = list(model.streams(rows[:6],np.array([6]),tag[:6],weights))
        offset = rows.copy()
        offset[:,[2,9]] += 550.
        full = list(model.streams(offset,np.array([8]),tag-415.,weights))
        for (a,i,x,d),(b,j,y,h) in zip(short,full,strict=True):
            self.assertEqual(a,b)
            np.testing.assert_equal(i,j[j<6])
            np.testing.assert_allclose(x,y[j<6],atol=1.e-9)
            np.testing.assert_allclose(d,h[j<6],atol=1.e-9)

    def test_no_bridge_through_missing_clock_or_new_link(self):
        rows,tag = track()
        rows[6,1] = 1.
        tag[1] = np.nan
        a,b = model.windows(rows,np.array([4,4]),tag)
        self.assertEqual(a[1].tolist(),[3,5,7])
        self.assertEqual(len(b[1]),0)
        with self.assertRaises(ValueError):
            list(model.windows(rows,np.array([7]),tag))

    def test_first_crossing_and_matched_control(self):
        ns = np.ones(27,int)
        ns[1] = 2
        current = np.zeros(ns.sum())
        current[2] = 50.
        labels = dict(current=current,lag=current*.1,verified=np.ones(len(current),bool))
        def issue(index):
            return first(ns,labels,np.array(index),np.ones(len(index)),
                         np.full(len(index),51.),.5)
        self.assertTrue(issue([2])['within5'][0,0,0])
        self.assertFalse(issue([1,2])['correct'][0,0,0])
        self.assertFalse(issue([0,2])['supported'][0,0,0])
        self.assertTrue(issue([2,4])['supported'][0,0,0])
        self.assertFalse(issue([2,4])['group_clean'][0,0,0])
        with self.assertRaises(ValueError):
            issue([2,1])

    def test_bad_fit(self):
        spec = json.loads(model.MODEL.read_text())
        spec['weights']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            model.validate(spec)
