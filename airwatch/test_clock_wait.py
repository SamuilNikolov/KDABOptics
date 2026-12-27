import math
import unittest

import numpy as np

from . import clock_wait as study


class WaitTests(unittest.TestCase):
    def test_only_delivered_evidence(self):
        rows = [(i+.5,(float(i),i+.3)) for i in range(5)]
        readings = {k:math.nan for t,k in rows}
        readings[rows[0][1]] = 0.
        readings[rows[4][1]] = 3.
        value,release = study.wait_for(rows,readings,1.5,'linear')
        self.assertEqual(list(value.values()),[0.,1.,2.,2.25,3.])
        self.assertEqual(list(release.values()),[.5,3.,4.,4.5,4.5])
        value,release = study.wait_for(rows,readings,3.5,'nearest')
        self.assertEqual(list(value.values()),[0.,1.,2.,2.,3.])
        self.assertEqual(list(release.values()),[.5,4.5,4.5,4.5,4.5])
        with self.assertRaises(ValueError):
            study.wait_for(rows[::-1],readings,1.5,'linear')

    def test_deadline_and_no_future_stamp(self):
        rows = [(i+.5,(float(i),i+.3)) for i in range(3)]
        values = {k:math.nan for t,k in rows}
        values[rows[0][1]] = 0.
        a,t = study.wait_for(rows,values,1.5,'linear')
        b,u = study.wait_for(rows+[(4.2,(3.,4.))],values|{(3.,4.):2.},1.5,'linear')
        self.assertTrue(all(b[k]==a[k] and t[k]==u[k] for _,k in rows))
        event = dict(first=dict(epoch=2.,decision=2.5,estimate=30.),delay=1.,
                     audit=dict(arrival=[2.3]),updates=[dict(n=1)],early=False,verified=True)
        triple = {'0':None,'1':event,'-1':None}
        self.assertEqual(study.score(triple,t,4.)[1,3],1)
        self.assertEqual(study.score(triple,t,4.)[1,7],2.5)
        row = study.score(triple,t,3.9)[1]
        self.assertEqual((row[0],row[3],row[5]),(1,0,1))

    def test_hold_baseline(self):
        seed = study.gaps.stagger.FIRST_SEED
        stop = lambda:False
        prior = dict(study.gaps.trial(seed,stop))
        result = dict(study.trial(seed,stop))
        self.assertEqual(len(result),40)
        for key,data in result.items():
            if key[2]==0.:
                old = prior[key[0],key[1],'hold']
                np.testing.assert_array_equal(data[:,:5],old[:,:5])
                np.testing.assert_array_equal(data[:,7],old[:,5])
            self.assertTrue(np.all(data[np.isfinite(data[:,6]),6]<=key[2]+1.e-8))
        with self.assertRaises(InterruptedError):
            next(study.trial(seed,lambda:True))
