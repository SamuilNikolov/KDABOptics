"""Exercise the input boundary and exactness of independent camera replay."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import single_replay as replay


def capture(*indexes):
    return dict(edge=1280, cameras=dict(cam0={'f': 3000}, cam1={'f': 20}),
                poses=['excluded'], frames=[[i, 1] for i in indexes])


def row(track=1):
    return dict(track=track, model=None, center_px=[20., 25.], anchor_px=[19., 24.],
                width_px=10., height_px=5.)


class Replay(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(replay.slots(capture(0, 3, 5), capture(0, 2, 5)),
                         ([0, 5], [0, 3, 5], [0, 2, 5]))
        for frames in ([], [1], [0, 0], [0, 480], [0, 5, 2]):
            with self.assertRaises(ValueError):
                replay.slots(capture(*frames), capture(0))

    def test_only_one_camera_current_exposure_and_allowed_slots(self):
        with TemporaryDirectory() as tmp, patch.object(replay, 'Recognition') as model, \
                patch.object(replay, 'pixels') as pixels:
            source = Path(tmp)
            data = capture(0, 1, 3)
            (source/'capture.json').write_text(json.dumps(data))
            pixels.return_value = [(0, 'first'), (1, 'excluded'), (3, 'third')]
            model.return_value.epochs = 2
            model.return_value.step.side_effect = [[], [row()]]
            result = replay.infer(source, 'guarded', [0, 3], lambda: None)
            self.assertEqual(result, [[0, []], [3, [row(1000001)]]])
            model.assert_called_once_with('guarded')
            meta = dict(edge=1280, cameras=dict(cam0={'f': 3000}), settled=True, time_s=0.)
            model.return_value.prepare.assert_called_once_with(meta)
            pixels.assert_called_once_with(source, data['frames'])
            calls = model.return_value.step.call_args_list
            self.assertEqual([x.args for x in calls], [(meta, 'first'), (dict(meta, time_s=.1), 'third')])
            self.assertTrue(all(not x.kwargs for x in calls))
            with self.assertRaisesRegex(ValueError, 'missing scheduled'):
                pixels.return_value = []
                replay.infer(source, 'guarded', [0], lambda: None)

    def test_exact_comparison_preserves_order_and_missing_detections(self):
        archived = [[0, [row(), row(2)]], [1, [row(3)]], [2, []]]
        reordered = [[0, [row(2), row()]], [1, [row(3)]], [2, []]]
        self.assertEqual(replay.compare(archived, archived)['exact'], 3)
        diff = replay.compare(reordered, archived)
        self.assertEqual((diff['exact'], diff['shared'], diff['max_abs_px']), (2, 3, 0.))
        changed = [[0, [dict(row(), model='unknown', width_px=10.25)]], [1, [row(4)]], [2, []]]
        self.assertEqual(replay.compare(changed, archived),
                         dict(frames=3, exact=1, archived=3, shared=1, added=1, removed=2,
                              label_changes=1, max_abs_px=.25))
        slight = [[1, [dict(row(), anchor_px=[19., 24.+1e-10])]]]
        self.assertEqual(replay.compare(slight, [[1, [row()]]])['exact'], 0)

    def test_refuse_different_times_and_duplicate_labels(self):
        with self.assertRaisesRegex(ValueError, 'replay times'):
            replay.compare([[1, []]], [[2, []]])
        with self.assertRaisesRegex(ValueError, 'duplicate optical'):
            replay.compare([[0, []]], [[0, [row(), row()]]])

    def test_freeze_matching_order_and_configuration(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'input').mkdir()
            (root/'input'/'pair.json').write_text('{}')
            config = {'version': 1}
            frozen = dict(config, order_sha256=replay.identifier(['input']))
            (root/'manifest.json').write_text(json.dumps(frozen))
            self.assertEqual(replay.config(root, config), (['input'], replay.identifier(frozen)))
            with self.assertRaises(ValueError):
                replay.config(root, {'version': 2})
            (root/'more').mkdir()
            (root/'more'/'pair.json').write_text('{}')
            with self.assertRaises(ValueError):
                replay.config(root, config)
