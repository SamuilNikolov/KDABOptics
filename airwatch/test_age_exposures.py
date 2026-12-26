import unittest

import numpy as np

from .age_exposures import ADDITIONAL,Exposures,MODES,camera_rows,evaluate,sample_weight
from .test_velocity_fit import fixture


def sample():
    first,update,audit = fixture(-1.,bias=0.,size=22.5)
    first.update(speed=45.)
    update.update(available_s=11.1)
    frames = []
    for i in range(111):
        t = i/10.
        b = np.array([45.*t-250.,800.,0.])
        obs = dict(eye_enu=[0.,0.,0.],ray_enu=b/np.linalg.norm(b),track=8)
        frames.append((t+.05,dict(t=t,epoch=1,observations=[obs])))
    return first,update,audit,frames


class ExposureTests(unittest.TestCase):
    def test_precision_controls_and_direction_rule(self):
        first,update,audit,frames = sample()
        camera = Exposures(frames)
        first['estimate'] = -22.5
        sparse,dense = camera.linked(update,audit)
        def energy(series):
            return np.sum(camera_rows(series,0.,np.array([]),800.)[:,:3]**2)
        ratio = sample_weight(dense[0]).sum()/sample_weight(sparse[0]).sum()
        self.assertGreater(ratio,1.)
        self.assertAlmostEqual(energy(sparse)*ratio,energy(dense),places=8)
        # Introduce a velocity error so the two fits differ.
        audit['fixes'][6][2][0] += 1.5
        baseline = evaluate(first,update,audit,camera)['scores']
        extended = evaluate(first,update,audit,camera,True)['scores']
        self.assertEqual(tuple(extended),MODES+ADDITIONAL)
        self.assertEqual({k:extended[k] for k in MODES},baseline)
        self.assertEqual(extended['by_sign'],extended['sparse'])
        first['estimate'] = 22.5
        reverse = evaluate(first,update,audit,camera,True)['scores']
        self.assertEqual(reverse['by_sign'],reverse['spline_dense'])

    def test_same_sampling_equal_methods(self):
        first,update,audit,frames = sample()
        first['estimate'] = -22.5
        audit['fixes'][6][2][0] += 1.5
        result = evaluate(first,update,audit,Exposures(frames[::10]),True)
        for m in ('spline_sparse','sparse_boost','dense_reduced'):
            self.assertAlmostEqual(result['scores'][m],result['scores']['spline_dense'])

    def test_straight_path_and_densities(self):
        first,update,audit,frames = sample()
        result = evaluate(first,update,audit,Exposures(frames))
        self.assertEqual(result['sparse'],12)
        self.assertGreater(result['dense'],45)
        self.assertEqual(tuple(result['scores']),MODES)
        for v in result['scores'].values():
            self.assertAlmostEqual(v,0.,places=5)

    def test_unavailable_and_unrelated_views(self):
        first,update,audit,frames = sample()
        # The next frame has the original track but arrives after decision.
        frames[2] = (12.,frames[2][1])
        with self.assertRaises(ValueError):
            Exposures(frames)
        first,update,audit,frames = sample()
        frames[102] = (11.2,frames[102][1])
        frames[4][1]['observations'][0]['track'] = 20
        frames[6][1]['epoch'] = 2
        sparse,dense = Exposures(frames).linked(update,audit)
        self.assertTrue(set(sparse[0]).issubset(dense[0]))
        self.assertFalse(set([.4,.6,10.2]).intersection(dense[0]))
        frames[110] = (11.2,frames[110][1])
        self.assertIsNone(Exposures(frames).linked(update,audit))

    def test_ambiguous_match_and_duplicate_frame(self):
        first,update,audit,frames = sample()
        with self.assertRaises(ValueError):
            Exposures(frames+frames[:1])
        view = frames[0][1]['observations']
        view.append(dict(view[0],track=2))
        self.assertIsNone(evaluate(first,update,audit,Exposures(frames)))

    def test_projection_and_track_id_invariance(self):
        first,update,audit,frames = sample()
        before = evaluate(first,update,audit,Exposures(frames))
        for _,frame in frames:
            frame['observations'][0]['track'] = 'opaque'
        self.assertEqual(before,evaluate(first,update,audit,Exposures(frames)))
        _,dense = Exposures(frames).linked(update,audit)
        matrix = camera_rows(dense,0.,np.array([]),800.)
        params = np.array([-250.,800.,0.,45.,0.,0.,0.,0.,0.])
        np.testing.assert_allclose(matrix@params,0.,atol=1.e-8)
