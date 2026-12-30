import csv
from datetime import datetime
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import unittest

from .tartan_catalog import Recording, parse, split


def enumerate_splits(records, active, key, k):
    units = sorted({key(r) for r in records})
    counts = [0]*3
    overlaps = [0, 0]
    held = complete = trials = 0
    for sample in combinations(units, k):
        trials += 1
        evaluation = [r for r in records if key(r) in sample and r.name in active]
        training = [r for r in records if key(r) not in sample]
        dates = {r.time.date() for r in evaluation}
        complete += len(dates-{r.time.date() for r in training})
        counts[min(2, len(dates))] += 1
        for r in evaluation:
            held += 1
            overlaps[0] += int(any(r.time == t.time for t in training))
            overlaps[1] += int(any(r.time.date() == t.time.date() for t in training))
    return ([Fraction(n, trials) for n in counts]
            + [Fraction(n, held) if held else None for n in overlaps]
            + [Fraction(complete, trials)])


class CatalogTests(unittest.TestCase):
    def test_exact_against_enumeration(self):
        records = [Recording(str(i), datetime(2022, 1, day, hour), 'CLR', 10., frozenset())
                   for i, (day, hour) in enumerate([(1, 1), (1, 1), (1, 2), (2, 1),
                                                   (2, 1), (3, 1), (4, 1)])]
        for unit, key in [('file', lambda r: r.name), ('start', lambda r: r.time),
                          ('date', lambda r: r.time.date())]:
            for k in range(1, len(set(map(key, records)))):
                for subset in [set(), {'0'}, {'1', '2', '4'}, {'0', '1', '2', '3', '4', '5', '6'}]:
                    r = split(records, subset, unit, k)
                    self.assertEqual([r[f] for f in ('no_condition', 'one_condition_date',
                                     'two_or_more_dates', 'same_start', 'same_date',
                                     'expected_whole_dates')],
                                     enumerate_splits(records, subset, key, k))

    def test_invalid_or_duplicate_metadata(self):
        header = 'video_name,aircraft,visibility,mist,fog,haze,sky_cover_l1,cloud_height_l1,rain,snow\n'
        row = '0_2022-10-12-11-12-13,1,7,FALSE,FALSE,FALSE,BKN,700,TRUE,FALSE\n'
        self.assertEqual(parse(header+row)[0].flags, {'rain'})
        for value in [row+row, row.replace('TRUE', 'missing'), row.replace(',7,', ',nan,'),
                      row.replace('2022-10', '2022-23'), row.replace('BKN', '?')]:
            with self.assertRaises(ValueError):
                parse(header+value)

    def test_public_counts(self):
        path = Path(__file__).resolve().parents[1]/'docs/metrics/tartan_catalog.csv'
        with path.open(encoding='utf-8', newline='') as f:
            data = list(csv.DictReader(f))
        rows = {(r['condition'], r['unit']): r for r in data}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(data), 27)
        for (c, u), r in rows.items():
            n, m = int(r['population']), int(r['condition_units'])
            k = int(r['held_out'])
            self.assertEqual(m, int(r[{'file': 'files', 'start': 'starts', 'date': 'dates'}[u]]))
            self.assertTrue(int(r['dates']) <= int(r['starts']) <= int(r['files']))
            self.assertEqual(n, int(rows['all', u]['condition_units']))
            miss = 1.
            for j in range(k):
                miss *= max(0, n-m-j)/(n-j)
            self.assertAlmostEqual(miss, float(r['no_condition']), places=13)
            self.assertAlmostEqual(1., sum(float(r[key]) for key in
                                   ('no_condition', 'one_condition_date', 'two_or_more_dates')))
            if not m:
                self.assertEqual((r['same_start'], r['same_date']), ('', ''))
                continue
            self.assertTrue(0 <= float(r['same_start']) <= float(r['same_date']) <= 1)
            if u != 'file':
                self.assertEqual(float(r['same_start']), 0.)
            if u == 'date':
                self.assertEqual(float(r['same_date']), 0.)
                self.assertAlmostEqual(float(r['expected_whole_dates']), k*m/n)
        self.assertEqual(rows['rain', 'date']['condition_units'], '7')
        self.assertEqual(rows['snow', 'date']['condition_units'], '1')
        self.assertAlmostEqual(float(rows['all', 'file']['same_start']), 90/550*440/549)
        self.assertAlmostEqual(float(rows['rain', 'file']['same_start']), 10/28*440/549)
