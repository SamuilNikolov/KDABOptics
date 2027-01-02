import math
import unittest

from .projection_age_decision import (
    ALPHA, COUNTS, DATA, DECISIONS, DELAY_MS, FRACTIONS, NORMAL, REFERENCE, TARGET,
    Z, distance, histograms, published, rates, read, sd_limit, verify_reference,
)


class AgeDecisionTests(unittest.TestCase):
    def test_receipt_counts_and_reference(self):
        rows = read(COUNTS)
        data = histograms(rows)
        self.assertEqual((data[4][0], data[12][0]), (3, 0))
        verify_reference(data, read(REFERENCE))
        wrong = [dict(r) for r in rows]
        for n, delta in [(1, 1), (2, -2), (3, 1)]:
            wrong[n]['sequences'] = str(int(wrong[n]['sequences']) + delta)
        # This change preserves the total number of reports and the number of schedules.
        altered = histograms(wrong)
        with self.assertRaisesRegex(ValueError, 'inconsistent reference probability'):
            verify_reference(altered, read(REFERENCE))
        for bad in (rows[:-1], rows + rows[:1], [dict(rows[0], sequences='4')] + rows[1:]):
            with self.assertRaises(ValueError):
                histograms(bad)
        for bad in (read(REFERENCE)[:-1], read(REFERENCE) + read(REFERENCE)[:1]):
            with self.assertRaises(ValueError):
                verify_reference(data, bad)

    def test_declaring_displacement_under_each_alternative(self):
        # Directly evaluate the distribution of the sum, in milliseconds.
        for n in range(1, 13):
            for common in FRACTIONS:
                sd = 100
                sum_sd = sd*math.sqrt(n + n*(n-1)*common)
                cutoff = n*DELAY_MS - Z*sum_sd
                self.assertAlmostEqual(NORMAL.cdf((cutoff-n*DELAY_MS)/sum_sd), ALPHA)
                freq = (0,)*n + (1,)
                self.assertAlmostEqual(rates(freq, sd, common)[0], NORMAL.cdf(cutoff/sum_sd))
                self.assertAlmostEqual(distance(n, sd, 0), math.sqrt(n))
                self.assertEqual(distance(n, sd, 1), 1)
        for args in [(0, 100, 1), (2, 0, .5), (1, math.nan, 0), (12, 100, 2)]:
            with self.assertRaises(ValueError):
                distance(*args)

    def test_empty_sequence_abstains(self):
        self.assertEqual(rates((3, 0, 0), 100, .5), (0., .5))
        self.assertAlmostEqual(rates((1, 1), 100, .5)[0]*2, rates((0, 1), 100, .5)[0])
        with self.assertRaises(ValueError):
            sd_limit((1, 9), 0)

    def test_limits(self):
        data = histograms(read(COUNTS))
        for freq in data.values():
            limits = [sd_limit(freq, c) for c in FRACTIONS]
            self.assertGreater(limits[0], limits[1])
            self.assertGreater(limits[1], limits[2])
            for c, s in zip(FRACTIONS, limits):
                self.assertAlmostEqual(rates(freq, s, c)[0], TARGET)
                self.assertLess(rates(freq, s + 1e-4, c)[0], TARGET)
                self.assertGreater(rates(freq, s - 1e-4, c)[0], TARGET)
            conditional = TARGET*sum(freq)/sum(freq[1:])
            self.assertAlmostEqual(limits[-1], DELAY_MS/(Z+NORMAL.inv_cdf(conditional)))

    def test_published_results(self):
        rows = published()
        self.assertEqual(len(rows), 30)
        self.assertEqual([{k: str(v) for k, v in row.items()} for row in rows], read(DECISIONS))
        text = (DATA.parent/'PROJECTION_AGE_DECISION.md').read_text(encoding='utf8')
        for r in rows:
            if r['sd_ms'] == 100:
                self.assertIn(f"| {r['scheduled']} | {r['shared_variance']:g} | "
                              f"{r['conditional_power_pct']:.2f}% | {r['scheduled_power_pct']:.2f}% | "
                              f"{r['max_sd_ms']:.2f} |", text)
                self.assertAlmostEqual(r['scheduled_false_pct'], 100*ALPHA*(1-r['empty']/r['sequences']))
