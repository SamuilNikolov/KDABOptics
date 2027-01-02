"""Reconcile published aggregates without private images, archives or NumPy."""
import unittest

from .projection_true_time_repeats import TABLE, read, verify


class RepeatedTimeComparison(unittest.TestCase):
    def test_denominators_and_changes(self):
        data = verify(read(TABLE))
        self.assertEqual(len(data), 117)
        use = data['along', 'matched']
        self.assertEqual((use['low'], use['high']), (9968, 10223))
        self.assertEqual(data['along', 'estimated_change']['lower'], 64)
        self.assertEqual(data['along', 'exact_change']['lower'], 59)
        self.assertEqual(data['along', 'exact_change']['higher'], 5)
        self.assertGreater(data['along', 'pooled_pp']['low'], 0)
        self.assertEqual(data['right', 'persistent_persistent'], use)
        self.assertEqual(data['right', 'pooled_pp']['tied'], 64)
        self.assertLess(data['control', 'pooled_pp']['low'], 0)
        self.assertGreater(data['control', 'pooled_pp']['high'], 0)

    def test_changes_to_summaries(self):
        rows = read(TABLE)
        for incomplete in (rows[1:], rows+[rows[-1]]):
            with self.assertRaises(ValueError):
                verify(incomplete)
        for name, field, value in [('lost_quiet', 'original', '67'),
                                    ('exact_gained', 'average', '12'),
                                    ('exact_change', 'tied', '3'),
                                    ('scheduled_pp', 'sd', 'nan'),
                                    ('pooled_pp', 'mcse', '0'),
                                    ('estimated_change', 'average', '-238'),
                                    ('usable_estimated_shared', 'original', '11099')]:
            data = read(TABLE)
            r, = [r for r in data if r['axis'] == 'along' and r['measure'] == name]
            r[field] = value
            with self.subTest(measure=name, field=field), self.assertRaises(ValueError):
                verify(data)

    def test_two_published_tables(self):
        data = verify(read(TABLE))
        doc = (TABLE.parents[1]/'PROJECTION_TRUE_TIME_REPEATS.md').read_text(encoding='utf8')
        lines = [line.strip('| ').split(' | ')[1:] for line in doc.splitlines()
                 if line.startswith('| ') and not line.startswith(('| Timing', '| Measure'))]
        self.assertEqual(len(lines), 10)
        i = 0
        for rule in ('estimated', 'exact'):
            for age, time in [('shared', 'before'), ('late100', 'after')]:
                keys = [('control', name+'_'+rule+'_'+age) for name in ('usable', 'event')]
                keys += [(axis, rule+'_'+time) for axis in ('control','along')]
                self.assertEqual(lines[i], [f"{data[k]['average']:,.2f}" for k in keys])
                i += 1
        measures = ('estimated_change', 'exact_change', 'difference', 'pooled_pp', 'equal_pp', 'scheduled_pp')
        for label, line in zip(measures, lines[4:], strict=True):
            for field, cell in zip(('original', 'average', 'sd', 'low', 'high'), line, strict=True):
                digits = 2 if label.endswith('_pp') or field in ('average', 'sd') else 0
                self.assertEqual(cell.replace('−', '-'),
                                 f"{data['along',label][field]:.{digits}f}")
