from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .delivery_replay import PROFILES,arrivals,verified_inputs
from .reserve_protocol import digest,write_once
from .test_arrival import frame,report


class DeliveryTests(unittest.TestCase):
    def test_transport_changes_arrival_only(self):
        frames = [frame(i/30.,0.)['data'] for i in range(300)]
        reports = [report(i/10.,0.)['data'] for i in range(100)]
        for profile in PROFILES:
            events = arrivals(frames,reports,profile,3)
            self.assertEqual(events,arrivals(frames,reports,profile,3))
            stamp = [e['arrival_s'] for e in events]
            self.assertEqual(sorted(stamp),stamp)
            for kind,source in [('frame',frames),('report',reports)]:
                selected = [e for e in events if e['kind']==kind]
                self.assertEqual(sorted([e['data'] for e in selected],key=lambda r:r['t']),source)
                self.assertTrue(all(e['data']['t']<=e['arrival_s'] for e in selected))
            self.assertGreaterEqual(stamp[-1],frames[-1]['t']+5.)

    def test_refuse_invalid_or_altered_replays(self):
        for profile,interval in [('other',.01),('prompt',0.),('slow',float('nan'))]:
            with self.assertRaises(ValueError):
                arrivals([{'t':1}],[],profile,0,interval)
        with TemporaryDirectory() as d:
            root = Path(d)
            files = {}
            for name in ('frames.jsonl','reports.jsonl'):
                path = root/name
                path.write_text('{"t":1}\n',encoding='utf8')
                files[name] = digest(path)
            write_once(root/'receipt.json',dict(files=files))
            self.assertEqual(verified_inputs(root),[[{'t':1}],[{'t':1}]])
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'changed source'):
                verified_inputs(root)
