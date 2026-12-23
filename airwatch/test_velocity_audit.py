from unittest import TestCase
from unittest.mock import patch

import numpy as np

from . import velocity_audit as audit
from .test_optical_velocity import sample
from .test_weather_fleet import trial


def fixture():
    scene,_ = trial()
    rec,actor,gt = scene
    rec.scene = np.arange(60)/10
    rec.lenses[0].eye = sample(0.)['eye_enu']
    frames = []
    for i,t in enumerate(rec.scene):
        point = sample(t)
        point.update(center_px=[80.,3.],width_px=48.)
        frames.append(dict(frame=i,t=t,observations=[point]))
    for name,x in gt.items():
        for k,v in x.items():
            x[k] = np.repeat(v[:1],len(frames),axis=0)
    gt[actor]['state'] = np.stack([f['observations'][0]['metric']['enu_m'] for f in frames])
    return (actor,'landing','blue'),{arm:(scene,frames) for arm in audit.native.ARMS}


class VelocityAuditTests(TestCase):
    def test_reference_uses_backward_difference(self):
        _,group = fixture()
        scene,frames = next(iter(group.values()))
        speeds,tracks = audit.reference(scene,frames)
        self.assertEqual(len(tracks),60)
        np.testing.assert_allclose(speeds[:,0],50.)
        np.testing.assert_allclose(speeds[:,1],-2.)
        scene[0].scene[-1] = scene[0].scene[-2]
        with self.assertRaises(ValueError):
            audit.reference(scene,frames)

    def test_matching_includes_all_arms_and_windows(self):
        # Every fixture point lies on E = 0.75 N + 350, relative to the eye.
        with patch.object(audit.velocity,'intersection',side_effect=lambda eye,ray,key:350./(ray[0]-.75*ray[1])):
            report = audit.compare([fixture()])
        rows = [r for r in report['coverage'] if r['actor']==r['coat']=='all']
        self.assertEqual(len(rows),16)
        self.assertEqual({r['exposures'] for r in rows},{59})
        self.assertEqual({r['accepted'] for r in rows if r['source']=='span'},{48,24})
        self.assertEqual(len(report['timing']),8)
        self.assertTrue(all(r['frames']==60 for r in report['timing']))
        for row in report['accuracy']:
            if row['source']=='span' and row['cohort']=='accepted':
                self.assertEqual(row['speed_abs95_mps'],0.)
                self.assertEqual(row['climb_abs95_mps'],0.)
        self.assertEqual({r['n'] for r in report['accuracy'] if r['cohort']=='paired'},{24})

    def test_missing_intersection_produces_empty_comparison(self):
        with patch.object(audit.velocity,'intersection',return_value=np.nan):
            report = audit.compare([fixture()])
        for row in report['accuracy']:
            if row['cohort']=='paired':
                self.assertEqual(row['n'],0)
                self.assertIsNone(row['speed_abs95_mps'])
        self.assertEqual({r['no_intersection'] for r in report['coverage'] if r['source']=='assume_07R'},{59})
        with self.assertRaises(ValueError):
            audit.compare([])
