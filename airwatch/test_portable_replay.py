from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .portable_replay import differences,snapshot,timings,verify,N


def obs(i,label=None):
    return dict(track=i,model=label,ray_enu=[1,0,0])


class PortableReplayTests(unittest.TestCase):
    def test_track_order_not_semantic(self):
        before = [obs(1),obs(2,'DA42')]
        a = snapshot(before)
        b = snapshot(before[::-1])
        result = differences([a,{}],[b,{}])
        self.assertEqual((result['changed_frames'],result['max_ray_delta_deg']),(0,0))
        self.assertEqual(result['shared_ids'],2)

    def test_switch_and_directional_abstention(self):
        a = snapshot([obs(1),obs(2,'DA42'),obs(3,'DA62'),obs(4)])
        b = snapshot([obs(1,'DA42'),obs(2),obs(3,'DA42'),obs(5)])
        b['1'][1] = [0,1,0]
        delta = differences([a],[b])
        for k in ('changed_frames','missing_ids','extra_ids','new_abstentions','new_labels','label_swaps'):
            self.assertEqual(delta[k],1)
        self.assertAlmostEqual(delta['max_ray_delta_deg'],90)

    def test_invalid_inputs(self):
        for bad in ([obs(1),obs(1)],[dict(obs(1),ray_enu=[0,0,0])]):
            with self.assertRaises(ValueError):
                snapshot(bad)
        with self.assertRaises(ValueError):
            differences([{}],[])
        with self.assertRaises(ValueError):
            timings(np.full((N,2),np.inf))

    def test_combined_budget(self):
        costs = [[4,30]]*N
        self.assertEqual(timings(costs)['inference']['over_30hz'],0)
        self.assertEqual(timings(costs)['decode_and_infer']['over_30hz'],N)

    def test_changed_clip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root/'clip'
            file.write_bytes(b'original')
            meta = dict(files={'clip':sha256(file.read_bytes()).hexdigest()})
            (root/'manifest.json').write_text(json.dumps(meta),encoding='utf8')
            self.assertEqual(verify(root)[0],meta)
            file.write_bytes(b'different')
            with self.assertRaises(ValueError):
                verify(root)
