"""Public checks on eligibility at each stage of the analytical delay calibration."""
import unittest

from .projection_donor import TABLE, read, verify


class CalibrationTest(unittest.TestCase):
    def setUp(self):
        self.rows = read(TABLE)

    def test_denominators(self):
        r = verify(self.rows)
        self.assertEqual(r['stereo']['ok'], 32267)
        self.assertEqual(r['fit']['ok'], 6834)
        self.assertEqual(r['turn']['usable'], 642)
        self.assertEqual(r['aircraft'], dict(zero_turns=6, one_turn=306, two_turns=168))
        self.assertEqual(r['pool'], dict(three_aircraft=24, four_aircraft=456))
        self.assertEqual(4*r['turn']['usable'], 4*(306 + 2*168))
        self.assertEqual(4*(306+168), 3*24+4*456)

    def test_omitted_duplicate_and_changed_counts(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1]):
            with self.assertRaises(ValueError):
                verify(rows)
        for i, original in enumerate(self.rows):
            rows = self.rows.copy()
            rows[i] = dict(original, count=int(original['count'])+1)
            with self.assertRaises(ValueError):
                verify(rows)

    def test_reassignments_preserving_totals(self):
        for stage, a, b in [('pool', 'three_aircraft', 'four_aircraft'),
                            ('turn', 'short_span', 'few_calibration'),
                            ('fit', 'too_few', 'short_span'),
                            ('aircraft', 'two_turns', 'one_turn')]:
            rows = [dict(r) for r in self.rows]
            for row in rows:
                if row['stage'] == stage:
                    row['count'] = int(row['count'])+{a: 1, b: -1}.get(row['outcome'], 0)
            with self.assertRaises(ValueError):
                verify(rows)


if __name__ == '__main__':
    unittest.main()
