"""Verify the typeset numerical rows against public camera results, without external packages."""
import csv
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
LABELS = {'None': ('control', 0), '25 m ahead': ('along', 25), '25 m behind': ('along', -25),
          '25 m right': ('right', 25), '25 m left': ('right', -25), '100 m right': ('right', 100)}


def rows(stem, **where):
    with (ROOT/'docs/metrics'/(stem+'.csv')).open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            if r['profile'] == 'guarded' and r['clock'] == 'shared' and all(
                    r[k] == str(v) for k, v in where.items()):
                yield r


def record(stem, **where):
    r, = rows(stem, **where)
    return r


def table(stem):
    src = (ROOT/'paper/sections/results.tex').read_text(encoding='utf8')
    _, rest = src.split(r'\label{tab:'+stem+'}')
    body = rest.split(r'\end{tabular}', 1)[0].split(r'\midrule', 1)[1]
    result = {}
    for line in body.splitlines():
        if '&' in line:
            label, *values = (v.strip() for v in line.strip().removesuffix('\\\\').split('&'))
            if label in result:
                raise ValueError('repeated table label')
            result[label] = tuple(values)
    return result


class Tables(unittest.TestCase):
    def test_primary(self):
        actual = table('response')
        expected = {}
        for label, (axis, m) in LABELS.items():
            r = record('report_projection', axis=axis, shift_m=m)
            n, w, new = (int(r[k]) for k in ('usable', 'warnings', 'gained_alerts'))
            expected[label] = (f'{n:,}', f'{w:,}', f'{100*w/n:.1f}', f'{new:,}' if m else '---')
        self.assertEqual(actual, expected)

    def test_reference(self):
        r = record('projection_anchors', axis='control', shift_m=0, subset='all')
        nn, ny, yn, yy = [int(r[k]) for k in ('neither', 'reference_only', 'measured_only', 'both')]
        cells = {'Quiet': (nn, ny, nn+ny), 'Warned': (yn, yy, yn+yy), 'Total': (nn+yn, ny+yy, nn+ny+yn+yy)}
        self.assertEqual(table('anchors'), {k: tuple(f'{n:,}' for n in v) for k, v in cells.items()})

    def test_scores_common_support(self):
        expected = {}
        offsets = {k: v for k, v in LABELS.items() if abs(v[1]) <= 25}
        offsets.update({'25 m higher': ('up', 25), '25 m lower': ('up', -25)})
        for label, (axis, m) in offsets.items():
            counts = []
            for rule in ('norm', 'weighted', 'horizontal'):
                match = dict(axis=axis, shift_m=m, rule=rule)
                r = record('projection_weight', **match)
                check = record('projection_weight_margin', mode='nominal', **match)
                size = r['common_quiet'] if m else r['usable']
                n = r['common_response'] if m else r['raw']
                self.assertEqual(n, check['common_response'] if m else check['raw'])
                self.assertEqual(size, check['common_quiet'] if m else check['matched'])
                if not counts:
                    counts.append(size)
                self.assertEqual(counts[0], size)
                counts.append(n)
            expected[label] = tuple(f'{int(n):,}' for n in counts)
        self.assertEqual(table('scores'), expected)

    def test_calibrated_persistence(self):
        for axis, counts in [('along', (24, 239, 510)), ('up', (7654, 6458, 0))]:
            for rule, n in zip(('norm', 'weighted', 'horizontal'), counts, strict=True):
                row = record('projection_weight_margin', axis=axis, shift_m=25, rule=rule, mode='joint')
                self.assertEqual((int(row['common_quiet']), int(row['common_response'])), (9058, n))
