"""Public checks on matched warnings before and after optical point substitution."""
import unittest

from .projection_anchor_groups import DATA, GROUPS, STATES, TABLE, calculate, published, read, summarize


class AnchorGroupsTests(unittest.TestCase):
    def test_four_decisions(self):
        for m, r, a, b in STATES:
            s = summarize({(m, r, a, b): 3})
            self.assertEqual(s['measured_control']-s['cleared']+s['added'], 3*r)
            self.assertEqual(s['common_measured'], 3*(1-m)*(1-r)*a)
            self.assertEqual(s['common_reference'], 3*(1-m)*(1-r)*b)
            self.assertEqual(s['common_measured'], s['new_both']+s['lost'])
            self.assertEqual(s['common_reference'], s['new_both']+s['gained'])
            self.assertEqual(s['new_measured'], s['common_measured']+s['measured_extra'])
            self.assertEqual(s['new_reference'], s['common_reference']+s['reference_extra'])

    def test_incomplete_or_inconsistent(self):
        rows = read(TABLE)
        for bad in (rows[:-1], rows+rows[:1]):
            with self.assertRaises(ValueError):
                calculate(bad)
        for change in (dict(flagged=-1), dict(windows=0, flagged=1),
                       dict(control_reference=2), dict(ranking='unknown'), dict(windows=618)):
            with self.assertRaises(ValueError):
                calculate([dict(rows[0], **change)]+rows[1:])
        for indexes, message in [([0], 'joint decisions'), ([0, 48], 'anchor margins')]:
            # Remove one flagged count from the all-quiet cell in one or both partitions.
            fake = [dict(row, flagged=0) if i in indexes else row for i, row in enumerate(rows)]
            with self.assertRaisesRegex(ValueError, message):
                calculate(fake)

    def test_scheduled_and_eligible_windows(self):
        groups = published()
        for ranking in ('control', 'forward'):
            def total(key):
                return sum(groups[ranking, p][key] for p in ('selected', 'other'))
            self.assertEqual(total('scheduled'), 15840)
            self.assertEqual(total('usable'), 11102)
            self.assertEqual(total('quiet_both'), 10312)
            self.assertEqual(total('new_both'), 794)
            self.assertEqual([total(k) for k in ('common_measured', 'common_reference',
                                                'measured_extra', 'reference_extra')], [904, 801, 16, 27])
        self.assertEqual(groups['control', 'selected']['flagged_cleared'], 189)
        self.assertEqual(groups['forward', 'selected']['flagged'], 0)

    def test_supplement(self):
        text = (DATA.parent/'PROJECTION_ANCHOR_GROUPS.md').read_text(encoding='utf8')
        groups = published()
        for key, label in zip(GROUPS, ('Five selected recordings', 'Other 50',
                                      'Six selected recordings', 'Other 49'), strict=True):
            fields = (('usable', 'measured_control', 'cleared', 'added', 'reference_control')
                      if key[0] == 'control' else
                      ('quiet_both', 'common_measured', 'lost', 'gained', 'common_reference'))
            counts = ' | '.join(f'{groups[key][k]:,}' for k in fields)
            self.assertIn(f'| {label} | {counts} |', text)
        c, other = (groups['control', p] for p in ('selected', 'other'))
        net = c['cleared']-c['added']
        self.assertIn(f"{net} of the net reduction of {net+other['cleared']-other['added']}", text)
        f, other = (groups['forward', p] for p in ('selected', 'other'))
        for k in ('common_measured', 'common_reference', 'quiet_both'):
            self.assertIn(f"{100*f[k]/(f[k]+other[k]):.2f}%", text)


if __name__ == '__main__':
    unittest.main()
