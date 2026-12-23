from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from . import native_pose as pose
from .test_weather_fleet import trial


def estimate():
    metric = dict(method='frontal_span',span_m=13.55,range_m=11.,enu_m=[31.,1.,0.],
                  vertical_speed_mps=None,ground_speed_mps=None,course_deg=None)
    return dict(status='conditional',metric=metric,model='DA42',visual_model='DA42',
                eye_enu=[20.,1.,0.],ray_enu=[1.,0.,0.],
                attitude=dict(heading_deg=1.,pitch_deg=-2.,roll_deg=179.))


def fixture():
    groups = {}
    for arm in pose.native.ARMS:
        scene,frames = trial()
        scene[2]['DA42']['state'] = np.pad(scene[2]['DA42']['state'],((0,0),(0,3)))
        for f in frames:
            for o in f['observations']:
                o['metric'] = None
        obs = frames[0]['observations'][0]
        obs.update(estimate())
        if arm==(1280,'guarded'):
            obs.update(model='DA62',visual_model='DA62')
            obs['metric']['span_m'] = 14.6
        if arm==(1920,'guarded'):
            frames[-1]['observations'][0].update(estimate())
        groups[arm] = scene,frames
    return ('DA42','landing','blue'),groups


class PoseTests(TestCase):
    def test_wrapping_bias_and_errors(self):
        truth = np.array([30.,1.,0.,359.,2.,-179.])
        delta = pose.errors(estimate(),truth,np.array([20.,1.,0.]))
        np.testing.assert_allclose(delta,[10.,1.,1.,0.,2.,-4.,-2.])
        stats = pose.summarize([delta])
        self.assertEqual(stats['pitch_deg_abs95'],4.)
        self.assertEqual(stats['roll_deg_bias50'],-2.)
        self.assertIsNone(pose.summarize([])['range_pct_abs50'])

    def test_reject_bad_pose_or_external_assumption(self):
        for change in [dict(method='assumed_centerline_07R'),dict(span_m=14.6),
                       dict(range_m=-1.),dict(ground_speed_mps=52.),dict(enu_m=[1.,2.,3.])]:
            observation = estimate()
            observation['metric'].update(change)
            with self.assertRaises(ValueError):
                pose.errors(observation,[30.,1.,0.,0.,0.,0.],np.array([20.,1.,0.]))

    def test_coverage_counts_wrong_types_and_gaps(self):
        result = pose.compare([fixture()])
        totals = {(r['width'],r['method']):r for r in result['coverage'] if r['actor']==r['coat']=='all'}
        low,high = totals[1280,'guarded'],totals[1920,'guarded']
        self.assertEqual((low['poses'],low['wrong_pose'],low['longest_gap_frames']),(1,1,2))
        self.assertEqual((high['poses'],high['wrong_pose'],high['longest_gap_frames']),(2,0,1))
        self.assertEqual({r['paired'] for r in totals.values()},{1})
        self.assertTrue(all(r['n']==1 for r in result['accuracy'] if r['cohort']=='paired'))
        self.assertEqual(pose.longest([False,True,True,False,True]),2)
        self.assertEqual(pose.longest([False]*4),0)

    def test_empty_intersection_has_no_pose_percentiles(self):
        case,group = fixture()
        group[1280,'rank'][1][0]['observations'][0]['metric'] = None
        data = pose.compare([(case,group)])
        self.assertTrue(all(r['n']==0 and r['vertical_m_abs95'] is None
                            for r in data['accuracy'] if r['cohort']=='paired'))
        group[1920,'rank'][1][0]['t'] = .001
        with self.assertRaisesRegex(ValueError,'unmatched'):
            pose.compare([(case,group)])

    def test_an_aircraft_does_not_bridge_clip_boundaries(self):
        key,group = fixture()
        other = deepcopy(group)
        for scene,frames in other.values():
            frames[0]['observations'][0]['metric'] = None
            frames[-1]['observations'][0]['metric'] = None
        rows = pose.compare([(key,group),(('DA42','landing','stock'),other)])['coverage']
        self.assertTrue(all(r['longest_gap_frames']==3 for r in rows if r['actor']==r['coat']=='all'))
        with self.assertRaisesRegex(ValueError,'duplicate'):
            pose.compare([(key,group),(key,group)])

    def test_requires_complete_records(self):
        with TemporaryDirectory() as tmp,patch.object(pose.native,'bind') as bind:
            with self.assertRaises(ValueError):
                pose.run(Path(tmp),Path(tmp)/'output')
            bind.assert_not_called()
