import unittest
import numpy as np

from . import geometry_control as g


class GeometryTests(unittest.TestCase):
    def test_reference(self):
        for fraction in g.ANGLES:
            path = g.trajectory(np.array([7.,8.,9.]),fraction)
            speed = .5*(path[2]-path[0])
            self.assertAlmostEqual(np.linalg.norm(speed),60.)
            self.assertAlmostEqual(np.linalg.norm(path[1]),1800.)
            self.assertAlmostEqual(np.linalg.norm(np.cross(path[1],speed))/1800/60,fraction)
        with self.assertRaises(ValueError):
            g.trajectory(np.arange(3.),0.)

    def test_time_matching(self):
        scenes = [g.scene(7200001,f) for f in (.10,1.)]
        a,b = scenes
        for index in (7,8,9,10,11,12,13):
            np.testing.assert_array_equal(a[index],b[index])
        self.assertEqual([x[0] for x in a[5]],[x[0] for x in b[5]])
        self.assertNotEqual(a[2][0]['observations'],b[2][0]['observations'])

    def test_age_delay(self):
        t = np.arange(0.,16.)
        original = g.trajectory(t,.5)
        source = dict(pulse=t,point=original)
        data = g.aged(source,8.)
        np.testing.assert_allclose(data['point'],g.trajectory(t-.5*(t>=8),.5))
        np.testing.assert_array_equal(source['point'],g.trajectory(t,.5))

    def test_pairing(self):
        scores = {('original',f):dict(false=np.zeros((6,2),bool)) for f in g.ANGLES}
        scores['original',1.]['false'][:3,0] = True
        row = next(r for r in g.summary(scores,6) if r['fraction']==1.)
        self.assertEqual(row['successes'],3)
        self.assertEqual(row['change_pp'],50.)
        self.assertAlmostEqual(row['se_pp'],50.)
