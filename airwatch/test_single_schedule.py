"""Tests for the independent, matched common/full camera sensitivity analysis."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

import numpy as np

from .field_scale import digest
from .reserve_protocol import identifier
from .single_schedule import associations, checkpoint, choose, difference, SHAPE


def row(k, x):
    return dict(track=k, anchor_px=[x, 22.], center_px=[20., 25.], width_px=10., height_px=5., model=None)


class Schedule(unittest.TestCase):
    def test_extra_exposure_can_resolve_prefix_tie(self):
        frames = [[n, [row(3, 10.), row(4, 12.)]] for n in range(15)]
        later = [[60, [row(3, 20.)]], [61, [row(4, 23.)]]]
        old, missing = choose(frames + later)
        new, ready = choose(frames + [[59, [row(4, 8.)]]] + later)
        self.assertEqual((old.status, old.track, missing), ('ambiguous', None, {}))
        self.assertEqual((new.status, new.track, new.count, new.second), ('used', 4, 16, 15))
        self.assertEqual(ready, {61: (23., 22., 20., 25., 10., 5., None)})

    def test_bad_exposures_and_duplicate_track(self):
        frames = [[n, [row(1, 21.)]] for n in range(15)]
        for extra in ([[14, []]], [[60, [row(1, 7.), row(1, 9.)]]], [[60, [row(1, np.nan)]]]):
            with self.assertRaises(ValueError):
                choose(frames + extra)

    def test_closest_observation_and_loss_reasons(self):
        frames = [[n, [row(1, n)]] for n in [*range(15), 74, 76]]
        selected, rows = choose(frames)
        age = np.full(SHAPE, .5)
        keep = np.ones(SHAPE, bool)
        keep[0, 0] = False
        times, reasons, xy = associations(selected, rows, age, keep)
        self.assertEqual((times[0, 0], reasons[0, 0]), (-1, 1))
        self.assertTrue(np.isnan(xy[0, 0]).all())
        self.assertEqual((times[1, 0], reasons[1, 0], xy[1, 0, 0]), (74, 0, 74))
        self.assertTrue((times[:, 1:] == -1).all())
        self.assertTrue((reasons[:, 1:] == 7).all())
        times, _, xy = associations(*choose([[0, []]]), age, keep)
        self.assertTrue((times == -1).all())
        self.assertTrue(np.isnan(xy).all())

    def test_warning_changes_are_disjoint_from_loss_of_support(self):
        def batch(values, masks):
            return np.column_stack([values, values])*np.array([1., 0.]), np.asarray(masks)

        old = batch([4., 5., 3., 6., 8., np.nan, 2.], [3, 3, 3, 11, 6, 8, 15])
        new = batch([5., 3., 6., 3., np.nan, 8., 2.], [3, 3, 5, 6, 2, 9, 15])
        result = difference(old, new)
        self.assertEqual(result['scheduled'], 7)
        self.assertEqual((result['common_usable'], result['full_usable']), (6, 6))
        self.assertEqual((result['common_warnings'], result['full_warnings']), (3, 3))
        self.assertEqual((result['both_usable'], result['same_report_mask']), (5, 3))
        self.assertEqual(result['changed_score'], 2)
        for k in ('support_gained', 'support_lost', 'warnings_lost_with_support',
                  'warnings_gained_with_support', 'added_same_mask', 'cleared_same_mask',
                  'added_changed_mask', 'cleared_changed_mask'):
            self.assertEqual(result[k], 1)
        for invalid in [batch([2.], [2]), batch([2.], [17]), batch([np.nan], [3])]:
            with self.assertRaises(ValueError):
                difference(invalid, invalid)

    def test_corrupt_file_and_mismatched_header(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            header = dict(version='v')
            path = root/(identifier(header)+'.zlib')
            payload = dict(common=[])
            data = dict(header=header, payload=payload, proof=identifier(payload))
            path.write_bytes(zlib.compress(json.dumps(data).encode()))
            proof = {path.name: digest(path)}
            self.assertEqual(checkpoint(root, dict(proof), header), (path.name, payload))
            data['header'] = dict(version='wrong')
            path.write_bytes(zlib.compress(json.dumps(data).encode()))
            with self.assertRaisesRegex(ValueError, 'changed replay'):
                checkpoint(root, proof, header)
            with self.assertRaisesRegex(ValueError, 'damaged payload'):
                checkpoint(root, {path.name: digest(path)}, header)
