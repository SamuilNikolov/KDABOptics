import unittest

import numpy as np

from .pose_confounds import Evidence,counts,hull,refit,select_motion,interval,px
from .test_pixel_pair import FakeLens
from .test_stereo_acquisition import scenario


def interval_row(lo,hi,ok=True):
    return Evidence(np.array([lo]),np.array([hi]),np.array([ok]))


class PoseConfounds(unittest.TestCase):
    def test_shared_calibration_step(self):
        class Shift(FakeLens):
            def rays(self,points):
                return super().rays(np.asarray(points)+[40.,0.,0.])
        a,b=scenario('intact',stop=304)
        lenses=a[0],b[0]
        moved=tuple(Shift(l.eye) for l in lenses)
        samples=[dict(slot=s,views=[eye[2]['samples'][s]['detections'] for eye in (a,b)])
                 for s in range(304)]
        inputs=dict(samples=samples)
        _,base=refit(inputs,lenses,lenses,0)
        group,late=refit(inputs,lenses,moved,240)
        key,when=select_motion(late)
        self.assertEqual((key,when),select_motion(base))
        self.assertIs(group.tracks[key].lenses,moved)
        for s,gap in [(90,0.),(237,0.),(303,40.)]:
            self.assertAlmostEqual(late[key][s]['prediction'][0,0]-base[key][s]['prediction'][0,0],gap,4)

    def test_envelope(self):
        k=(1,2)
        a=interval_row(-28.,-20.)
        b=interval_row(-13.,-4.)
        good=np.array([False])
        r,wrong=hull([(k,a,good),(k,b,~good)])
        self.assertEqual((r.lower.item(),r.upper.item()),(-28.,-4.))
        self.assertTrue(r.classify()['unresolved'].item())
        self.assertTrue(wrong.item())
        self.assertTrue(r.classify(-40.)['behind'].item())
        self.assertFalse(hull([(k,a,good),((2,1),b,good)])[0].eligible.item())
        with self.assertRaises(ValueError):
            hull([])

    def test_missing_or_conflicting_views(self):
        k=(1,1)
        bad=np.array([False])
        for invalid in (interval_row(-5.,5.,False),interval_row(np.nan,np.nan)):
            row=hull([(k,interval_row(50.,55.),bad),(k,invalid,bad)])
            self.assertEqual(counts(row,0,row)['missing'],1)
            self.assertEqual(counts(row,0,row)['ahead'],0)

    def test_control_change(self):
        good=np.array([False])
        base=interval_row(-5.,5.),good
        shifted=interval_row(20.,22.)
        self.assertEqual(counts((shifted,good),0,base)['alerts_on_nominal_clear'],1)
        invalid=counts((shifted,~good),0,base)
        self.assertEqual(invalid['alerts_on_nominal_clear'],0)
        self.assertEqual(invalid['unsupported'],1)

    def test_persistent_offset(self):
        # A shared constant translation disappears from the two-window difference
        # at a constant speed. An offset step does not.
        draws=px.pair.replay.randomize('pose-test','evaluation')
        q=px.pair.replay.QUERIES
        point=np.zeros((len(q),2,3))
        point[:,1,0]=36.
        radio=np.zeros_like(draws[4])
        def solve():
            return interval((point,np.zeros(len(q),bool),None),radio,np.array([1.,0.,0.]),draws)[0]
        baseline=solve()
        point[:,0,0]+=50.
        all_frames=solve()
        point[q<8.,0,0]=0.
        change=solve()
        self.assertGreater(np.count_nonzero(change.eligible),200)
        for attr in ('lower','upper'):
            np.testing.assert_allclose(getattr(all_frames,attr),getattr(baseline,attr))
            np.testing.assert_allclose(getattr(change,attr)+50.,getattr(baseline,attr),atol=1.e-8)
