"""Audit exposure and replay overlap using the published frequencies only."""
from pathlib import Path
import unittest

from .projection_shared_frames import TABLE, USES, read, summarize


class SharedFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.uses = read(TABLE), read(USES)
        cls.c = summarize(cls.rows, cls.uses)
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_SHARED_FRAMES.md').read_text(encoding='utf8')

    def test_replays_and_times(self):
        c = self.c
        self.assertEqual((c['scheduled'], c['large'], c['triple']), (5280, 188, 96))
        self.assertEqual((c['common_replay'], c['common_window'], c['later']), (96, 96, 92))
        self.assertEqual([c['large_at', t] for t in ('6','10','14')], [94, 94, 0])
        self.assertEqual([c['multiplicity', m] for m in range(4)], [5184, 4, 92, 0])
        self.assertIn(f"In {c['later']} replays", self.doc)

    def test_images_and_pairs(self):
        c = self.c
        self.assertEqual((c['shared'], c['only_large'], c['only_prefix'], c['union']), (46, 27, 0, 73))
        self.assertEqual((c['prefix'], c['decision'], c['matched'], c['shared_in_history']), (342, 341, 341, 46))
        self.assertEqual((c['large_shared_uses'], c['large_uses']), (459, 615))
        self.assertIn(f"{c['large_shared_uses']} of the {c['large_uses']} lateral pairs", self.doc)
        self.assertIn(f"{c['shared']} shared exposures and {c['only_large']} used only", self.doc)

    def test_reject_inconsistent_schedule(self):
        for change in (dict(first='1', second='0'), dict(cutoff='6'), dict(count='3')):
            rows = [dict(r, **change) if r['cutoff'] == '10' else r for r in self.rows]
            with self.assertRaises(ValueError):
                summarize(rows, self.uses)

    def test_reject_unmatched_pair_or_duplicate(self):
        bad = [dict(r, matched='0') if r['prefix'] == '25' else r for r in self.uses]
        for rows in (bad, self.uses+self.uses[:1], self.uses[1:]):
            with self.assertRaises(ValueError):
                summarize(self.rows, rows)


if __name__ == '__main__':
    unittest.main()
