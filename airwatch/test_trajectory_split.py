"""Exercise optical archive eligibility without accessing recordings."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import trajectory_split as study


def rows(n, changes=None):
    changes = changes or {}
    return [dict(serial=str(i), scene_s=str(6+i/30.+changes.get(i, 0.))) for i in range(n)]


class Split(unittest.TestCase):
    def test_duplicates_and_first_interval_only(self):
        ids = list(range(530))
        ids[1:1] = [0]*20
        self.assertEqual(study.timing(ids, rows(530)), ('trajectory_unverified', 6., 480, 20, 0))
        self.assertEqual(study.timing([0]+list(range(50, 530)), rows(530))[0], 'too_few')
        self.assertEqual(study.timing(list(range(432)), rows(432))[0], 'trajectory_unverified')

    def test_off_grid_and_invalid_exposures(self):
        self.assertEqual(study.timing(list(range(480)), rows(480, {20: .001}))[0], 'off_grid')
        for ids, table in [([], []), ([0], []), ([0, 1], rows(2, {1: -.5})),
                           ([0], rows(1)*2), ([0], rows(1, {0: float('nan')}))]:
            with self.assertRaises(ValueError):
                study.timing(ids, table)

    def test_exact_decimal_endpoint_is_excluded(self):
        table = [dict(serial=str(i), scene_s=f'{57.02+i/30.:.8f}') for i in range(481)]
        status, _, exposures, held, off = study.timing(list(range(481)), table)
        self.assertEqual((status, exposures, held, off), ('trajectory_unverified', 480, 0, 0))

    def test_camera_and_trajectory_checks(self):
        with TemporaryDirectory() as tmp, patch.object(study, 'STORE', Path(tmp)):
            folder = Path(tmp)/'set'/'one'
            folder.mkdir(parents=True)
            def review(training=()):
                return study.review(folder, training, lambda path, size_only=False:
                                    None if size_only else path.read_bytes())[1]
            self.assertEqual(review(), 'missing_media')
            (folder/'Live.mp4').write_bytes(b'placeholder')
            (folder/'timestamps.csv').write_text('serial,scene_s\n0,0\n')
            (folder/'film.json').write_text(json.dumps(dict(camera_indices=[0], serials=[0])))
            trial = dict(actor=study.MODELS[0], edge=1280, lenses={'cam0': dict(height=720, projection=1, fov=8.)})
            (folder/'trial.json').write_text(json.dumps(trial))
            self.assertEqual(review(), 'missing_request')
            self.assertEqual(review({'set/one'}), 'training')
            config = folder.parent/'request.json'
            config.write_text('{"offline":false}')
            self.assertEqual(review(), 'offline_unverified')
            config.write_text('{"offline":true}')
            self.assertEqual(review(), 'too_few')
            config.write_text('{"offline":true,"trajectory":"distinct"}')
            with self.assertRaisesRegex(ValueError, 'additional trajectory'):
                review()
            trial['edge'] = 1920
            (folder/'trial.json').write_text(json.dumps(trial))
            self.assertEqual(review(), 'different_camera')
