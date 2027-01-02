"""Independent arithmetic checks on aggregate simulator and constructed field counts."""
from itertools import product
from pathlib import Path
import unittest

from .projection_balance import balance, published


class PairBalanceTests(unittest.TestCase):
    def test_all_membership_and_warning_states(self):
        for m0, md in product((0, 3, 5), repeat=2):
            for c, d in product(range(1+bool(m0)), range(1+bool(md))):
                match = bool(m0 and m0 == md)
                result = balance(original=c, displaced=d, gain=int(match and d > c), loss=int(match and c > d),
                                 both=int(match and c and d), matched=int(match),
                                 original_only=int(m0 > 0 and md == 0), displaced_only=int(md > 0 and m0 == 0),
                                 changed=int(m0*md != 0 and not match),
                                 original_only_warned=int(c and not md), displaced_only_warned=int(d and not m0))
                self.assertEqual(result['raw_change'], d-c)
                self.assertEqual(result['matched_change'], d-c if match else 0)
                self.assertEqual(result['unmatched_change'], 0 if match else d-c)
                self.assertEqual(result['changed_original'], c if m0*md and not match else 0)
                self.assertEqual(result['changed_displaced'], d if m0*md and not match else 0)

    def test_invalid_margins(self):
        empty = dict(original=0, displaced=0, gain=0, loss=0, both=0, matched=0, changed=0,
                     original_only=0, displaced_only=0, original_only_warned=0, displaced_only_warned=0)
        for k in ('gain', 'loss', 'both', 'original', 'displaced', 'original_only_warned',
                  'displaced_only_warned'):
            with self.assertRaises(ValueError):
                balance(**dict(empty, **{k: 1}))

    def test_panel(self):
        data = published()
        self.assertEqual(len(data), 264)
        affected = set()
        for key, r in data.items():
            self.assertEqual(r['raw_change'], r['matched_change']+r['unmatched_change'])
            if r['unmatched_change']:
                affected.add(key)
        self.assertEqual(affected, {k for k in data if k[2] == 'right' and abs(k[3]) >= 60})
        self.assertEqual(len(affected), 32)
        r = data['guarded', 'shared', 'right', 100]
        self.assertEqual((r['unmatched_original'], r['unmatched_displaced']), (442, 1607))
        self.assertEqual((r['changed_original'], r['original_only_warned']), (82, 360))
        self.assertEqual((r['matched_change'], r['raw_change']), (5973, 7138))
        r = data['bundled', 'receipt', 'right', -100]
        self.assertEqual((r['unmatched_change'], r['raw_change']), (-1010, 3581))

    def test_supplement(self):
        path = Path(__file__).resolve().parents[1]/'docs/PROJECTION_BALANCE.md'
        text = path.read_text(encoding='utf8')
        for (profile, clock, axis, m), v in published().items():
            if (profile, clock) != ('guarded', 'shared') or not (v['unmatched_change'] or m == 25):
                continue
            label = 'forward' if axis == 'along' else 'right' if m > 0 else 'left'
            keys = ('matched', 'gain', 'loss', 'unmatched_original', 'unmatched_displaced',
                    'matched_change', 'raw_change')
            self.assertIn(f"| {abs(m)} m {label} | "+' | '.join(f'{v[k]:,}' for k in keys)+' |', text)


if __name__ == '__main__':
    unittest.main()
