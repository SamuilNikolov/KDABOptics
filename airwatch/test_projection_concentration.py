"""Public checks on the concentration of warnings across repeated optical measurements."""
import unittest

from .projection_concentration import HIST, PARTS, calculate, partition, published, ranks, read


class ConcentrationTests(unittest.TestCase):
    def test_tied_cutoff(self):
        self.assertEqual(ranks({5: 1, 3: 2, 1: 5, 0: 3}),
                         dict(groups=11, contributors=8, total=16, peak=5, cutoff=3,
                              minimum=2, included=3, selected=11))
        self.assertEqual(ranks({3: 1, 2: 2})['minimum'], 2)
        for freq in ({}, {0: 1}, {-1: 1}, {2: 0}, {1: -3}, {1.5: 1}):
            with self.assertRaises(ValueError):
                ranks(freq)

    def test_group_kept_even_if_order_reverses(self):
        hist, (a, b) = partition([[(7, 8), (0, 7)], [(1, 8), (8, 8)], [(0, 0), (1, 2)]])
        self.assertEqual(hist, {7: 1, 1: 1, 0: 1})
        self.assertEqual(a, dict(part='selected', groups=1, events=7, opportunities=8,
                                 repeat_events=0, repeat_opportunities=7))
        self.assertEqual(b['repeat_events'], 9)
        self.assertEqual(b['repeat_opportunities'], 10)

    def test_missing_and_impossible_counts(self):
        for rows in ([], [[(1, 2)]], [[(1, 2), (3, 2)]], [[(1, 2), (0, 2)], [(1, 2)]]):
            with self.assertRaises(ValueError):
                partition(rows)
        h, p = read(HIST), read(PARTS)
        for a, b in ((h[:-1], p), (h+h[:1], p), (h, p[1:]), (h, p+p[:1])):
            with self.assertRaises(ValueError):
                calculate(a, b)
        for field in ('groups', 'events', 'opportunities', 'repeat_events', 'repeat_opportunities'):
            with self.assertRaises(ValueError):
                calculate(h, [dict(p[0], **{field: int(p[0][field])+1})]+p[1:])

    def test_recordings(self):
        table = published()
        for endpoint, contributing, minimum, included, events, total in (
                ('control', 32, 5, 5, 391, 756), ('forward', 33, 6, 6, 519, 920),
                ('right', 40, 19, 25, 6959, 10346), ('excess', 40, 17, 17, 4738, 9426)):
            r = table['recording', endpoint]
            self.assertEqual([r[k] for k in ('contributors', 'minimum', 'included', 'selected', 'total')],
                             [contributing, minimum, included, events, total])
        for (u, e), r in table.items():
            if e == 'right':
                self.assertEqual(r['event_pct'], r['opportunity_pct'])
                self.assertEqual(r['repeat_event_pct'], r['repeat_opportunity_pct'])

    def test_manuscript_recording_shares(self):
        folder = HIST.parents[2]/'paper'
        results = (folder/'sections/results.tex').read_text(encoding='utf8')
        guide = (folder/'README.md').read_text(encoding='utf8')
        paragraph, = [s for s in results.split('\n\n') if s.startswith('Five recordings supplied')]
        rows = published()
        for endpoint, label in [('control', 'unshifted'), ('forward', 'new forward')]:
            r = rows['recording', endpoint]
            count = {5: 'Five', 6: 'Six'}[r['included']]
            windows = 'usable' if endpoint == 'control' else 'quiet'
            events = f"{r['selected']} of {r['total']} {label} warnings"
            self.assertIn(f"{count} recordings supplied {r['opportunity_pct']:.2f}\\% "
                          f"of {windows} windows but {events}", paragraph)
            self.assertIn(f"{r['repeat_opportunity_pct']:.2f}\\%", paragraph)
            self.assertIn(f"{r['repeat_event_pct']:.2f}\\%", paragraph)
            self.assertIn(f"{count} recordings supplied {events}", guide)
            self.assertIn(f"{r['event_pct']:.2f}%", (HIST.parents[1]/'PROJECTION_CONCENTRATION.md')
                          .read_text(encoding='utf8'))

    def test_supplement(self):
        text = (HIST.parents[1]/'PROJECTION_CONCENTRATION.md').read_text(encoding='utf8')
        for (u, e), r in published().items():
            line = (f"| {u} | {e} | {r['contributors']}/{r['groups']} | {r['peak']} | "
                    f"{r['minimum']} | {r['included']} | {r['selected']}/{r['total']} | "
                    f"{r['event_pct']:.2f} / {r['opportunity_pct']:.2f} | "
                    f"{r['repeat_event_pct']:.2f} / {r['repeat_opportunity_pct']:.2f} |")
            self.assertIn(line, text)


if __name__ == '__main__':
    unittest.main()
