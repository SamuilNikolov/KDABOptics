"""Rehearse the first warning on the frozen version 4 camera and synthetic inputs."""
from copy import deepcopy
from math import atan, cos, hypot, sin
from pathlib import Path
import unittest
from unittest.mock import patch

from . import rooftop_distance as distance, rooftop_first_sign as first
from .rooftop_paired import compare, load
from .test_rooftop_first_sign import view


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
FILES = tuple(EXAMPLES/('synthetic_'+s+'.json') for s in (
    'rooftop_v2', 'timing_sources', 'rooftop_projection', 'rooftop_landmarks'))


class FirstWarning(unittest.TestCase):
    def setUp(self):
        self.manifest, self.sources, self.outcomes, self.survey = map(load, FILES)
        self.segment = self.manifest['segments'][0]
        self.encounter = self.segment['encounters'][0]
        self.row = self.outcomes['entries'][0]
        self.pos = self.row['positions']
        self.frames = [f for w in self.row['windows'] for f in w['control']['frames']]

    def checked(self):
        answer = compare(self.manifest, self.sources, self.outcomes, landmarks=self.survey)
        return answer['paired']['development']['first_sign']

    def rescore(self):
        """Independent pinhole calculation for this north-facing camera only."""
        anchors = dict(zip(self.row['track_frames'], self.row['anchors_px'], strict=True))
        for j, window in enumerate(self.row['windows']):
            for arm, result in window.items():
                frames = [None]*4
                dx = dy = count = mask = 0
                for bit in range(4):
                    k = 4*j+bit
                    p = self.pos[k]
                    if p is None or p['enu_m'] is None:
                        continue
                    e, n, z = p['enu_m']
                    if arm == 'forward':
                        if p['course_en'] is None:
                            continue
                        a, b = p['course_en']
                        e, n = e+25*a, n+25*b
                    u, v = 960+8000*(e-10)/(n-20), 540-8000*(z-30)/(n-20)
                    if not (-.5 <= u < 1919.5 and -.5 <= v < 1079.5):
                        continue
                    frames[bit] = self.frames[k]
                    x, y = anchors[frames[bit]]
                    dx, dy = dx+u-x, dy+v-y
                    count += 1
                    mask |= 1 << bit
                result.update(frames=frames, mask=mask, score=hypot(dx, dy)/(8*count) if count >= 2 else None)

    def test_constructed_prefix_and_control_order(self):
        original = deepcopy(self.outcomes)
        with patch.object(first, 'estimate', wraps=first.estimate) as solver:
            data = self.checked()
        self.assertEqual(self.outcomes, original)
        self.assertEqual(solver.call_count, 1)
        cam, observations = solver.call_args.args
        self.assertEqual(observations, [((1480, 500), (360, 5020)), ((1520, 500), (385, 5020)),
                                        ((1560, 500), (410, 5020))])
        self.assertEqual(first.estimate(cam, observations), (None, (25, 0)))
        f, r = data['forward'], data['right']
        self.assertEqual(data['entries'], 1)
        self.assertEqual(data['screening']['eligible'], 1)
        self.assertEqual(data['control']['first_close_s'], {6: 0, 10: 1, 14: 0})
        self.assertEqual((f['first_close_s'][6], f['prefix_pairs'][3], f['sign']['fixed_positive']), (1, 1, 1))
        self.assertEqual(f['control_order']['none_through_warning'], 1)
        self.assertEqual(set(f['fixed_positive_pct'].values()), {100})
        self.assertEqual((r['quiet'], r['warned'], r['no_usable']), (1, 0, 0))
        self.assertEqual(r['fixed_positive_pct']['per_entry'], 0)
        self.assertIsNone(r['fixed_positive_pct']['per_warning'])
        self.assertIsNone(r['fixed_positive_pct']['per_fixed_fit'])

    def test_transverse_three_streams_and_independent_geometry(self):
        with patch.object(distance, 'estimate', wraps=distance.estimate) as observer:
            data = self.checked()
        self.assertEqual(observer.call_count, 2)
        printed = (EXAMPLES.parent/'ROOFTOP_DISTANCE.md').read_text(encoding='utf8')
        # At 5 km north one pixel here represents 0.625 m east.
        # The control only moves away from the ray in its second window.
        for call, offsets, name, band in zip(observer.call_args_list,
                                             ((0, 0, 0, -25, -25), (25, 25, 25)),
                                             ('control', 'forward'), ('positive_2', 'negative_3'), strict=True):
            self.assertFalse(call.kwargs)
            cam, pairs = call.args
            self.assertEqual(len(pairs), len(offsets))
            self.assertEqual(data[name]['prefix_pairs'][len(pairs)], 1)
            self.assertEqual([x-10-(u-960)*5/8 for ((u, _), (x, _)) in pairs], list(offsets))
            angles = [atan((u-960)/8000) for ((u, _), _) in pairs]
            length = hypot(sum(map(sin, angles)), sum(map(cos, angles)))
            expected = -sum(dx*cos(a) for dx, a in zip(offsets, angles, strict=True))/length
            display = f'{expected:+.2f}'.replace('-', '−')
            k, = [t for t, n in data[name]['first_close_s'].items() if n]
            row = (('Original', '—') if name == 'control' else ('Forward', display))
            self.assertIn(f'| {row[0]} | {k} s | {len(pairs)} | {display} | {row[1]} |', printed)
            for value in distance.estimate(cam, pairs)[1].distance:
                self.assertAlmostEqual(float(value), expected, places=11)
            self.assertEqual(data[name]['transverse']['measured_m'][band], 1)
        self.assertNotIn('imposed_change_m', data['control']['transverse'])
        self.assertEqual(data['forward']['transverse']['imposed_change_m']['fixed']['negative_3'], 1)
        self.assertEqual(data['right']['transverse']['available'], 0)
        self.assertIn('| Rightward | Quiet | — | — | — |', printed)
        self.assertEqual(sum(data['right']['transverse']['missing'].values()), 0)

    def test_no_later_positions_or_control_information_in_fit(self):
        original = self.checked()
        for p in self.pos[4:]:
            if p is not None:
                p.update(enu_m=None, course_en=None)
        self.rescore()
        result = self.checked()
        self.assertEqual(result['control']['quiet'], 1)
        self.assertEqual(result['forward'], original['forward'])
        # A later turn creates a rightward warning, but cannot move the forward cutoff.
        self.pos[4].update(enu_m=[485, 5020, 55], course_en=[0, 1])
        self.pos[5].update(enu_m=[510, 5020, 55], course_en=[0, 1])
        self.rescore()
        changed = self.checked()
        self.assertEqual(changed['right']['first_close_s'][10], 1)
        self.assertEqual(changed['forward'], original['forward'])

    def test_preserve_isolated_pair_and_earlier_control(self):
        for p in self.pos[1:3]:
            p['course_en'] = None
        self.rescore()
        f = self.checked()['forward']
        self.assertEqual(f['first_close_s'][14], 1)
        # One pair in window one, two in window two and two surviving the image edge in window three.
        self.assertEqual(f['prefix_pairs'][5], 1)
        self.assertEqual(f['control_order']['earlier'], 1)
        self.pos[0]['course_en'] = None
        self.rescore()
        self.assertEqual(self.checked()['forward']['prefix_pairs'][4], 1)

    def test_original_error_and_same_window_control(self):
        for p in self.pos[:3]:
            p['enu_m'][0] -= 50
        self.rescore()
        f = self.checked()['forward']
        self.assertEqual(f['control_order']['same'], 1)
        self.assertEqual(f['sign']['fixed_nonpositive'], 1)
        self.assertEqual(f['transverse']['measured_m']['positive_3'], 1)
        self.assertEqual(f['transverse']['imposed_change_m']['fixed']['negative_3'], 1)
        self.assertEqual(f['fixed_positive_pct']['per_fixed_fit'], 0)

    def test_turn_and_rightward_equivalence(self):
        for p in self.pos[:3]:
            p['course_en'] = [0, 1]
        self.rescore()
        r = self.checked()['right']
        self.assertEqual((r['first_close_s'][6], r['sign']['fixed_positive']), (1, 1))
        # The shifted points share a +50 m EN residual. The individual imposed shifts oppose.
        for p, dx in zip(self.pos[:3], (1, -1, 1), strict=True):
            p['course_en'] = [dx, 0]
            p['enu_m'][0] += 50-25*dx
        self.rescore()
        f = self.checked()['forward']
        self.assertEqual(f['shifts_at_warning'], dict(fixed=0, varying=1))
        self.assertEqual(f['sign']['varying_mixed'], 1)
        self.assertEqual(f['transverse']['measured_m']['negative_4'], 1)
        self.assertEqual(f['transverse']['imposed_change_m']['varying']['negative_2'], 1)
        self.assertEqual(sum(f['transverse']['imposed_change_m']['fixed'].values()), 0)
        self.assertEqual(f['fixed_positive_pct']['per_warning'], 0)
        self.assertIsNone(f['fixed_positive_pct']['per_fixed_fit'])

    def test_rank_loss_keeps_warning(self):
        self.row['anchors_px'][15:18] = [[1480, 500]]*3
        self.rescore()
        f = self.checked()['forward']
        self.assertEqual((f['warned'], f['sign']['rank_deficient'], f['fixed_fits']), (1, 1, 0))
        self.assertEqual(f['transverse']['available'], 1)
        self.assertEqual(f['transverse']['measured_m']['negative_4'], 1)
        self.assertIsNone(f['fixed_positive_pct']['per_fixed_fit'])

    def test_warning_survives_bearing_failure(self):
        cam = view([[1, 0, 0], [0, 1, 0], [0, 0, 1]])
        arms = ('control', 'forward', 'right')
        counts = {arm+'_'+key: 1 for arm in arms for key in ('usable', 'warnings')}
        positions = [dict(enu_m=[50, 20, 130], course_en=[1, 0])]*2+[None]*10
        pixels = {arm: cam.project(p) for arm, p in zip(arms, ((50, 20, 130), (75, 20, 130),
                                                                (50, -5, 130)), strict=True)}
        for u, reason in ((1100, 'vertical'), (900, 'unresolved_axis')):
            block = {a: {0: (px, (1300, 1100)), 1: (px, (u, 1100))} for a, px in pixels.items()}
            windows = [block]+[{a: {} for a in arms} for _ in range(2)]
            row = first.audit(cam, positions, windows, 'eligible', counts)
            info = first.summarize([('flight', 'session', row)])
            for name in arms:
                self.assertEqual(info[name]['warned'], 1)
                self.assertEqual(info[name]['transverse']['missing'][reason], 1)
                self.assertEqual(info[name]['transverse']['available'], 0)

    def test_ineligible_optical_entry_is_retained(self):
        self.row['positions'] = self.pos = [None]*12
        self.rescore()
        for link in ('ambiguous', 'unlinked'):
            self.encounter['link'] = link
            result = self.checked()
            self.assertEqual(result['screening'][link], 1)
            for arm in ('control', 'forward', 'right'):
                self.assertEqual(result[arm]['no_usable'], 1)
                self.assertEqual(result[arm]['transverse']['available'], 0)
        self.encounter['link'] = 'independent'
        self.segment['frozen'] = False
        self.assertEqual(self.checked()['screening']['unfrozen'], 1)
        self.segment['frozen'] = True
        self.sources['sources'][1]['independent_of_target_fit'] = False
        self.assertEqual(self.checked()['screening']['failed_screen'], 1)
        self.sources['sources'][1]['independent_of_target_fit'] = True
        self.encounter['updates'] = []
        self.assertEqual(self.checked()['screening']['no_bounded_window'], 1)

    def test_short_track_and_missing_course(self):
        for p in self.pos:
            if p is not None:
                p['course_en'] = None
        self.rescore()
        result = self.checked()
        self.assertEqual((result['screening']['eligible'], result['control']['warned'],
                          result['forward']['no_usable'], result['right']['no_usable']), (1, 1, 1, 1))
        self.assertEqual(result['control']['transverse']['measured_m']['positive_2'], 1)
        self.row['track_frames'].pop(0)
        self.row['anchors_px'].pop(0)
        self.pos[:] = [None]*12
        self.rescore()
        self.assertEqual(self.checked()['screening']['no_track_window'], 1)

    def test_group_means_and_empty_split(self):
        kept = []
        def capture(rows):
            kept.extend(rows)
            return {}
        with patch.object(first, 'summarize', side_effect=capture):
            self.checked()
            self.encounter['link'] = 'unlinked'
            self.pos[:] = [None]*12
            self.rescore()
            self.checked()
        a, b = (r[2] for r in kept)
        rows = [('A', '1', a), ('A', '1', a), ('B', '1', b), ('C', '1', b),
                ('D', '2', b), ('E', '2', b)]
        rates = first.summarize(rows)['forward']['fixed_positive_pct']
        self.assertAlmostEqual(rates['per_entry'], 100/3)
        self.assertEqual(rates['per_warning'], 100)
        self.assertEqual(rates['per_entry_equal_flight'], 20)
        self.assertEqual(rates['per_entry_equal_session'], 25)
        self.assertEqual(set(first.summarize([])['right']['fixed_positive_pct'].values()), {None})
        a['forward', 'distance', 'negative_3'] = 0
        with self.assertRaises(ValueError):
            first.summarize(rows)
        a['forward', 'distance', 'negative_3'] = 1
        a['forward', 'change', 'fixed', 'negative_3'] = 0
        with self.assertRaises(ValueError):
            first.summarize(rows)
        a['forward', 'change', 'fixed', 'negative_3'] = 1
        a['forward', 'fixed_positive'] = 0
        with self.assertRaises(ValueError):
            first.summarize(rows)

    def test_older_versions_omit_sign(self):
        for name in ('paired', 'track', 'score'):
            old = load(EXAMPLES/f'synthetic_rooftop_{name}.json')
            p = compare(self.manifest, self.sources, old)['paired']['development']
            self.assertNotIn('first_sign', p)
