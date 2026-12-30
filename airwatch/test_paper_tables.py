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
        for label in ('None', '25 m ahead', '25 m behind', '25 m right'):
            axis, m = LABELS[label]
            r = record('projection_axis_cutoff', axis=axis, shift_m=m, rule='horizontal', percentile=95)
            if m:
                counts = r['common_quiet'], r['common_reference'], r['common_response']
            else:
                norm = record('projection_axis_cutoff', axis=axis, shift_m=m, rule='norm', percentile=95)
                self.assertEqual(norm['usable'], r['usable'])
                counts = r['usable'], norm['raw'], r['raw']
            expected[label] = tuple(f'{int(n):,}' for n in counts)
        for label, z in [('25 m higher', 25), ('25 m lower', -25)]:
            r = record('projection_height', up_m=z, axis='control', shift_m=0, rule='horizontal')
            self.assertEqual(r['contrast'], 'calibrated_norm')
            expected[label] = tuple(f'{int(r[k]):,}' for k in ('common_quiet', 'common_ref', 'common_new'))
        self.assertEqual(table('scores'), expected)
