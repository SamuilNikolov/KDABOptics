import unittest
import numpy as np

from .speed_profile import Sample,profile,affine
from .speed_stream import reader
from .epoch_bias import contrast
from .freshness import Fix
from .epoch_report import episodes
from .sparse_demo import events


class SpeedTests(unittest.TestCase):
    def test_constant_speed_and_hidden_lag(self):
        samples = [Sample(i,-25.,1.,50.,1000.) for i in range(30)]
        x = profile(samples,drift=True)
        self.assertTrue(x['constant_speed_ambiguous'])
        for m in (x,x['drifting_clock']):
            self.assertEqual(m['sign'],0)
            self.assertIsNone(m['displacement_m'])
            lo,hi = m['displacement_interval_m']
            self.assertLess(lo,-25.)
            self.assertGreater(hi,0.)

    def test_constant_and_drifting_delays(self):
        for shift in (-25.,0.,25.):
            for drift in (0.,.45):
                samples = [Sample(i,shift-(.1+drift*i/47.)*v,1.,v,800.) for i,v in
                           enumerate(45.+30.*np.sin(np.arange(48)/9.))]
                x = profile(samples,drift=True)
                if not drift:
                    self.assertAlmostEqual(x['lag_s'],.1)
                    self.assertAlmostEqual(x['displacement_m'],shift)
                m = x['drifting_clock']
                self.assertEqual(m['sign'],int(np.sign(shift)))
                self.assertAlmostEqual(m['displacement_m'],shift,places=6)

    def test_profile_encloses_feasible_clock_grid(self):
        t = np.arange(12)/11.
        x = np.linspace(.3,.9,12)
        v = 30.+20.*np.sin(np.arange(12)/3.)
        a = np.column_stack([x,-x*v*(1-t),-x*v*t])
        y = a@np.array([16.,.12,.43])
        cov = np.eye(12)
        m = affine(a,y,cov,.6,3.)
        lo,hi = m['displacement_interval_m']
        b,c = np.meshgrid(np.linspace(-.6,.6,301),np.linspace(-.6,.6,301))
        r = y[:,None]-a[:,1:]@np.vstack((b.ravel(),c.ravel()))
        centers = x@r/(x@x)
        rem = 9.-np.sum((r-x[:,None]*centers)**2,axis=0)
        mask = rem>=0.
        delta = np.sqrt(rem[mask]/(x@x))
        self.assertAlmostEqual(lo,min(centers[mask]-delta),delta=.02)
        self.assertAlmostEqual(hi,max(centers[mask]+delta),delta=.02)

    def test_guard_against_velocity_drift(self):
        for step in (False,True):
            fixes = [Fix(t,t+.1,(t*30.+(25. if step and t>=5 else 0.),0.,0.),.6,
                         (30. if step else 34.,0.,0.)) for t in range(10)]
            result = contrast(fixes,dict(before=5),(.09,3.,.5))
            self.assertEqual(result['advantage']>4.,step)

    def test_nonincreasing_and_short_segments(self):
        s = Sample(1.,0.,1.,50.,100.)
        self.assertIsNone(profile([s]*4))
        with self.assertRaises(ValueError):
            profile([s]*10)

    def test_track_and_epoch_reset(self):
        tape = events('timed_shift')
        for e in tape:
            if e['kind']=='frame' and e['data']['t']>6.5:
                e['data']['epoch'] = 2
        rows = list(reader('DEMO',1).run(tape))
        self.assertTrue(rows[5]['profile'])
        self.assertIsNone(rows[-1]['profile'])
        self.assertFalse(any(r['profile'] for r in reader('DEMO',2).run(tape)))

    def test_episode_gap(self):
        self.assertEqual(episodes([]),0)
        self.assertEqual(episodes([0,2,12,22.01,23]),2)
