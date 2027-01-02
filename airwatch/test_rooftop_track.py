"""Exposure provenance checks on synthetic observations with deliberately incomplete tracks."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
import unittest

from .rooftop_paired import compare, load, main
from .rooftop_schedule import Packet
from .rooftop_track import assignments


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
FILES = tuple(EXAMPLES/('synthetic_'+s+'.json') for s in (
    'rooftop_v2', 'timing_sources', 'rooftop_track'))


class FrameAuditTests(unittest.TestCase):
    def setUp(self):
        self.data, self.sources, self.outcomes = map(load, FILES)
        self.s = self.data['segments'][0]
        self.e = self.s['encounters'][0]
        self.row = self.outcomes['entries'][0]
        self.w = self.row['windows']
        self.times = self.s['clock']['exposures_us']

    def audit(self):
        return compare(self.data, self.sources, self.outcomes)['paired']['development']

    def clear(self):
        for w in self.w:
            for a in w.values():
                a.update(mask=0, score=None, frames=[None]*4)

    def test_inventory_intersection(self):
        original = deepcopy((self.data, self.sources, self.outcomes))
        result = self.audit()
        self.assertEqual(original, (self.data, self.sources, self.outcomes))
        self.assertEqual(result['track_support'], dict(recorded_pairs=12, recorded_windows=3,
                         recorded_only_pairs=3, track_only_pairs=0, eligible_pairs=9, eligible_windows=3,
                         changed_frame_pairs=0, stable_track_pairs=9, stable_matched_windows=2))
        self.assertEqual(result['counts']['matched'], 2)
        self.assertEqual(result['counts']['different_reports'], 1)
        self.assertEqual(result['by_matched_windows'], [0, 0, 1, 0])

    def test_missing_detection_without_replacement(self):
        self.row['track_frames'].remove(65)
        with self.assertRaises(ValueError):
            self.audit()
        for a in self.w[1].values():
            a.update(mask=2, score=None, frames=[None, 75, None, None])
        result = self.audit()
        self.assertEqual(result['scheduled'], 3)
        self.assertEqual(result['track_support']['eligible_windows'], 2)
        self.assertEqual(result['counts']['matched'], 1)

    def test_replacement_at_last_permitted_microsecond(self):
        # Exposure error 5,001 us and epoch error 10,000 us leave 34,999 us.
        self.times[26] = 2534999
        self.row['track_frames'][15] = 26
        for a in self.w[0].values():
            a['frames'][0] = 26
        self.assertEqual(self.audit()['track_support']['changed_frame_pairs'], 1)
        self.times[26] += 1
        with self.assertRaises(ValueError):
            self.audit()
        for a in self.w[0].values():
            a.update(mask=6, frames=[None, 35, 45, None])
        self.assertEqual(self.audit()['track_support']['eligible_pairs'], 8)

    def test_midpoint_tie_and_same_mask_substitution(self):
        self.times[25:27] = [2480000, 2520000]
        self.row['track_frames'].insert(16, 26)
        support = self.audit()['track_support']
        self.assertEqual(support['stable_track_pairs'], 8)
        self.assertEqual(support['stable_matched_windows'], 1)
        self.assertEqual(support['eligible_pairs'], 9)
        self.w[0]['forward']['frames'][0] = 26
        with self.assertRaises(ValueError):
            self.audit()
        self.w[0]['control']['frames'][0] = 26
        with self.assertRaises(ValueError):
            self.audit()

    def test_recording_gate_at_earliest_receipt(self):
        # The nearest raw frame can occur too late under the timing allowance.
        # An earlier track observation would pass in isolation.
        times = self.times[:15] + [2780000, 2798000]
        reports = [Packet('one', 2800000, (2797000, 2797000))]
        counts, windows = assignments(0, reports, times, 5000, (True, 2000, []), list(range(16)), True)
        self.assertEqual(counts['track_only_pairs'], 1)
        self.assertEqual(counts['eligible_pairs'], 0)
        self.assertEqual(windows[0][0], 0)

    def test_bounds_and_types(self):
        initial = self.row['track_frames']
        for values in ([False]+initial[1:], initial+[151], initial+[150], [1]+initial, initial[::-1],
                       [-1]+initial, initial+[136.0], None, initial[1:]):
            self.row['track_frames'] = values
            with self.assertRaises(ValueError):
                self.audit()
        self.row['track_frames'] = initial
        for frames in ([25, 35, 45, 55], [25, 35, 45], None, [None]*4, [25., 35, 45, None]):
            self.w[0]['control']['frames'] = frames
            with self.assertRaises(ValueError):
                self.audit()

    def test_incomplete_prefix_and_unresolved_link(self):
        self.clear()
        for count in (14, 0):
            self.row['track_frames'] = list(range(count)) + ([25, 35] if count else [])
            r = self.audit()
            self.assertEqual(r['scheduled'], 3)
            self.assertEqual(r['track_support']['recorded_only_pairs'], 12)
            self.assertEqual(r['track_support']['eligible_pairs'], 0)
        self.e['link'] = 'ambiguous'
        self.assertEqual(self.audit()['track_support']['recorded_pairs'], 0)
        self.assertEqual(self.audit()['by_matched_windows'], [1, 0, 0, 0])

    def test_source_withdrawal_and_split_conflict(self):
        self.s['clock']['record'] = 'unregistered'
        with self.assertRaises(ValueError):
            self.audit()
        self.clear()
        self.assertEqual(self.audit()['track_support']['eligible_pairs'], 0)
        self.data['segments'].append(dict(deepcopy(self.s), recording='second', split='evaluation'))
        self.outcomes['entries'].append(dict(deepcopy(self.row), recording='second'))
        self.assertIsNone(compare(self.data, self.sources, self.outcomes)['paired'])

    def test_failed_camera_fit_preserves_unscored_entry(self):
        self.s['clock']['jitter_us'] = None
        self.clear()
        r = self.audit()
        self.assertEqual(r['scheduled'], 3)
        self.assertFalse(any(r['track_support'].values()))
        self.row['track_frames'].append(len(self.times))
        with self.assertRaises(ValueError):
            self.audit()

    def test_no_optical_entry(self):
        self.e.update(link='radio_only', entry_us=None)
        self.outcomes['entries'] = []
        r = self.audit()
        self.assertFalse(any(r['track_support'].values()))
        self.assertEqual((r['scheduled'], r['radio_only']), (0, 1))

    def test_summary_excludes_private_indices(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(list(map(str, FILES))), 0)
        for key in ('track_frames', '"frames"', self.s['session'], self.s['recording'], self.e['flight']):
            self.assertNotIn(key, output.getvalue())


if __name__ == '__main__':
    unittest.main()
