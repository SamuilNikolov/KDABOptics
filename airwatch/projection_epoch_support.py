"""Check the true epoch of each original pair after scoring. No new frame selection."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import struct
import zlib


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'
SUMMARY = ROOT/'projection_epoch_support.csv'
CLOCKS = ('shared', 'late100')
ARMS = (('control', 0), ('along', 25), ('right', 25))


def require(ok):
    if not ok:
        raise ValueError('inconsistent epoch comparison')


def in_time(frame, receipt_s, jitter_s):
    """Compare in 1/60 s units. Nominal age is 30 units, extra age 6, tolerance 3."""
    numerator, denominator = jitter_s.as_integer_ratio()
    delta = (2*frame-60*receipt_s+30)*denominator-60*numerator
    flags = abs(delta) <= 3*denominator, abs(delta+6*denominator) <= 3*denominator
    require(all(flags) == (delta == -3*denominator))
    return flags


def decisions(trials, window):
    """The archived masks and residuals alone determine the warning outcomes."""
    masks = {mask[window] for mask, _ in trials}
    require(len(masks) == 1)
    bits, = masks
    require(0 <= bits <= 15)
    usable = bits.bit_count() >= 2
    alarms = []
    for _, delta in trials:
        x, y = delta[2*window:2*window+2]
        if usable:
            require(math.isfinite(x) and math.isfinite(y))
            alarms.append(math.hypot(x, y) >= 5.)
        else:
            require(math.isnan(x) and math.isnan(y))
            alarms.append(False)
    ctrl, forward, right = alarms
    return bits, Counter(windows=1, usable=int(usable), control=int(ctrl), quiet=int(usable and not ctrl),
                         forward=int(forward), right=int(right), new_forward=int(forward and not ctrl),
                         new_right=int(right and not ctrl))


def groups(n, k):
    require(0 <= k <= n <= 4)
    yield 'cell', n, k
    if n >= 2:
        yield 'usable', '', ''
        yield ('every' if k == n else 'none' if k == 0 else 'partial'), '', ''
        if k >= 2:
            yield 'at_least_two', '', ''


def vector(blob, code, size):
    return struct.unpack('<'+str(size)+code, zlib.decompress(blob))


def analyse(clock, views):
    history = {i: vector(raw, 'd', 96*12)
               for i, raw in clock.execute('SELECT id,jitter_s FROM passages')}
    require(len(history) == 9)
    counts = defaultdict(Counter)
    passages = defaultdict(Counter)
    take = list(views.execute("SELECT id,passage FROM views WHERE profile='guarded'"))
    require(len(take) == 55 and set(p for _, p in take) == set(history))
    for i, passage in take:
        frames, trials = [], []
        for mode in CLOCKS:
            blob, = views.execute('SELECT slots FROM checks WHERE id=? AND clock=?',
                                  (i, mode)).fetchone()
            frames.append(vector(blob, 'h', 96*12))
            arms = []
            for axis, m in ARMS:
                mask, delta = views.execute("""SELECT pairs,delta FROM trials
                    WHERE id=? AND clock=? AND axis=? AND shift=?""", (i, mode, axis, m)).fetchone()
                arms.append((vector(mask, 'B', 288), vector(delta, 'd', 576)))
            trials.append(arms)
        require(frames[0] == frames[1])
        for w in range(288):
            scores = [decisions(arms, w) for arms in trials]
            bits = scores[0][0]
            require(bits == scores[1][0])
            flags = []
            for q in range(4*w, 4*w+4):
                frame = frames[0][q]
                require(bool(bits & (1 << (q%4))) == (frame >= 0))
                if frame >= 0:
                    flags.append(in_time(frame, 3+q%12, history[passage][q]))
            for j, mode in enumerate(CLOCKS):
                n, k = len(flags), sum(pair[j] for pair in flags)
                totals = scores[j][1]
                totals.update(reports=n, within=k, both=sum(map(all, flags)), either=sum(map(any, flags)))
                for key in groups(n, k):
                    counts[mode, *key].update(totals)
                    passages[mode, *key][passage] += 1
    rows = []
    for mode in CLOCKS:
        denom = passages[mode, 'usable', '', '']
        require(len(denom) == 9)
        order = [('cell', n, k) for n in range(5) for k in range(n+1)]
        order.extend((g, '', '') for g in ('usable', 'every', 'partial', 'none', 'at_least_two'))
        columns = counts[mode, 'usable', '', ''].keys()
        for group, n, k in order:
            key = mode, group, n, k
            items = passages[key]
            limits = []
            if group == 'every':
                limits = [100*(items.total()-items[p])/(denom.total()-denom[p]) for p in denom]
            rows.append(dict(clock=mode, group=group, pairs=n, marked=k, passages=len(items),
                             **{col: counts[key][col] for col in columns},
                             omit_min_pct=round(min(limits), 6) if limits else '',
                             omit_max_pct=round(max(limits), 6) if limits else ''))
    return rows


def read_csv(path):
    with path.open(encoding='utf8') as f:
        return list(csv.DictReader(f))


def public_check(rows):
    """Reconcile the archived decisions with the primary published comparison."""
    require(len(rows) == 40)
    reference = {(x['clock'], x['axis']): x for x in read_csv(ROOT/'report_projection.csv')
                 if x['profile'] == 'guarded' and x['clock'] in CLOCKS
                 and (x['axis'], int(x['shift_m'])) in ARMS}
    matched, = [int(x['measured']) for x in read_csv(ROOT/'projection_clock_audit.csv')
                if x['scope'] == 'exposure_minus_epoch']
    for mode in CLOCKS:
        selected = [x for x in rows if x['clock'] == mode]
        require(len(selected) == 20)
        cells = [x for x in selected if x['group'] == 'cell']
        require(len(cells) == 15 and {(int(x['pairs']), int(x['marked'])) for x in cells}
                == {(n, k) for n in range(5) for k in range(n+1)})
        for row in selected:
            def v(key):
                return int(row[key])
            require(0 <= v('passages') <= min(9, v('windows')))
            require(bool(v('passages')) == bool(v('windows')))
            require(min(v('control'), v('quiet'), v('both')) >= 0)
            if row['group'] == 'every':
                require(0 <= float(row['omit_min_pct']) <= float(row['omit_max_pct']) <= 100)
            else:
                require(row['omit_min_pct'] == row['omit_max_pct'] == '')
            require(v('control')+v('quiet') == v('usable') <= v('windows'))
            require(v('both') <= v('within') <= v('either') <= v('reports'))
            for axis in ('forward', 'right'):
                require(0 <= v('new_'+axis) <= v('quiet'))
                require(0 <= v(axis)-v('new_'+axis) <= v('control'))
            if row['group'] == 'cell':
                require(v('reports') == v('pairs')*v('windows'))
                require(v('within') == v('marked')*v('windows'))
                require(v('usable') == v('windows')*int(v('pairs') >= 2))
                continue
            require(row['pairs'] == row['marked'] == '')
            part = [r for r in cells if (row['group'], '', '') in
                    groups(int(r['pairs']), int(r['marked']))]
            for col in ('windows', 'usable', 'control', 'quiet', 'forward', 'right', 'new_forward',
                        'new_right', 'reports', 'within', 'both', 'either'):
                require(v(col) == sum(int(r[col]) for r in part))
        require({x['group'] for x in selected} ==
                {'cell', 'usable', 'every', 'partial', 'none', 'at_least_two'})
        usable, = [x for x in selected if x['group'] == 'usable']
        require(sum(int(x['reports']) for x in cells) == matched)
        require(int(usable['passages']) == 9)
        for label, axis in [('control', 'control'), ('forward', 'along'), ('right', 'right')]:
            prior = reference[mode, axis]
            require(sum(int(x['windows']) for x in cells) == int(prior['windows']))
            require(int(usable['usable']) == int(prior['usable']) == int(prior['matched']))
            require(int(usable[label]) == int(prior['warnings']))
            if axis != 'control':
                require(int(usable['new_'+label]) == int(prior['gained_alerts']))
    for subset in ('cell', 'usable'):
        def total(mode, col):
            return sum(int(x[col]) for x in rows if x['group'] == subset and x['clock'] == mode)
        for col in ('windows', 'reports', 'either', 'both'):
            require(total('shared', col) == total('late100', col))
        require(sum(total(m, 'within') for m in CLOCKS) ==
                total('shared', 'either')+total('shared', 'both'))
    for n in range(5):
        sizes = [sum(int(x['windows']) for x in rows if x['group'] == 'cell'
                     and int(x['pairs']) == n and x['clock'] == mode) for mode in CLOCKS]
        require(sizes[0] == sizes[1])


def calculate(root):
    paths = [root/(s+'-v1.sqlite') for s in ('pixel-clock', 'report-projection')]
    with closing(sqlite3.connect(paths[0].resolve().as_uri()+'?mode=ro', uri=True)) as clock, \
            closing(sqlite3.connect(paths[1].resolve().as_uri()+'?mode=ro', uri=True)) as views:
        hashes, = views.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()
        with paths[0].open('rb') as f:
            require(json.loads(hashes)['source'] == hashlib.file_digest(f, 'sha256').hexdigest())
        rows = analyse(clock, views)
    public_check(rows)
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path, nargs='?', help='optional private v1 archive directory')
    parser.add_argument('--write', type=Path, help='fresh aggregate CSV, requires archives')
    args = parser.parse_args()
    if args.archives is None:
        if args.write:
            parser.error('writing requires archives')
        public_check(read_csv(SUMMARY))
        print('Reconciled 40 public rows with original warning totals.')
    else:
        rows = calculate(args.archives)
        if args.write:
            with args.write.open('x', newline='', encoding='utf8') as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        require(read_csv(args.write or SUMMARY) == [{k: str(v) for k, v in r.items()} for r in rows])
        print('Verified both ages and 40 summaries against the archived decisions.')
