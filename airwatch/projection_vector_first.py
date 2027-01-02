"""Reproduce the first-warning direction comparison from aggregate counts only."""
from collections import Counter
from fractions import Fraction

from .projection_vector_sign import FILES, PAIRED, paired, published, read


TABLE = 'projection_vector_first'
GROUPS = TABLE+'_groups'
KEYS = ('forward_window', 'right_window', 'forward_signs', 'right_signs')
GROUP_KEYS = ('quiet', 'paired', 'forward_first', 'right_first', 'forward_final', 'right_final',
              'all_right_first', 'all_right_final')
TIMES = (6, 10, 14)


def require(ok):
    if not ok:
        raise ValueError('inconsistent direction counts at warning')


def frequency(value):
    n = int(value)
    require(n >= 0 and str(n) == str(value))
    return n


def classify(a, b):
    """First and final status, including absent estimates."""
    require(a in ('C', 'I', 'U') and b in ('C', 'I', 'U'))
    return Counter(n=1, **{a+b: 1}, first=int(a == 'C'), final=int(b == 'C'),
                   unavailable=int(a == 'U'), final_unavailable=int(b == 'U'))


def group_counts(window, forward, right):
    """One quiet control, with or without a forward warning."""
    c = Counter(quiet=1, all_right_first=int(right[0] == 'C'), all_right_final=int(right[-1] == 'C'))
    if window:
        c.update(paired=1, forward_first=int(forward[window-1] == 'C'), right_first=c['all_right_first'],
                 forward_final=int(forward[-1] == 'C'), right_final=c['all_right_final'])
    return c


def summarize(rows, groups):
    older = published()
    reference = read(PAIRED)
    common = paired(reference, older)
    forward, right = older['along', 25], older['right', 25]
    expected = Counter({(int(r['forward_warn']), int(r['forward_correct']), int(r['right_correct'])):
                        int(r['encounters']) for r in reference})
    joint, totals, seen = Counter(), Counter(), set()
    cells = {key: Counter() for key in ('forward', 'right', 'all_right', *TIMES)}
    simultaneous = {name: Counter() for name in ('six', 'own', 'later', 'final')}
    for row in rows:
        require(set(row) == {*KEYS, 'encounters'})
        n = frequency(row['encounters'])
        i, j = (frequency(row[k]) for k in KEYS[:2])
        f, r = (row[k] for k in KEYS[2:])
        key = i, j, f, r
        require(n > 0 and key not in seen and i in range(4) and j == 1)
        seen.add(key)
        require(len(f) == len(r) == 3 and set(f+r) <= set('CIU'))
        # Both shifts use the same bearing rows. A rank failure may precede a usable fit.
        require(all((a == 'U') == (b == 'U') for a, b in zip(f, r)))
        require(f[2] != 'U' and 'U' not in f.lstrip('U'))
        joint[int(i > 0), int(f[2] == 'C'), int(r[2] == 'C')] += n
        for k, count in group_counts(i, f, r).items():
            totals[k] += n*count
        def add(label, a, b):
            for k, count in classify(a, b).items():
                cells[label][k] += n*count
        add('all_right', r[0], r[2])
        if i:
            add('right', r[0], r[2])
            add('forward', f[i-1], f[2])
            add(TIMES[i-1], f[i-1], f[2])
            for label, a, b in (('six', 0, 0), ('own', i-1, 0), ('later', i-1, i-1), ('final', 2, 2)):
                simultaneous[label][f[a]+r[b]] += n
    require(joint == expected and sum(joint.values()) == forward['quiet'])
    require(totals['paired'] == common['n'] and totals['all_right_final'] == right['correct_new'])
    require(sum(cells[t]['n'] for t in TIMES) == common['n'])
    require(cells[14]['IC'] == cells[14]['CI'] == 0)
    for k in ('forward', 'right'):
        require(cells[k]['final'] == common[k] and cells[k]['first'] == totals[k+'_first'])
    require(cells['all_right']['n'] == right['new'])
    require(simultaneous['final']['CC'] == common['both'])
    require(simultaneous['final']['II'] == common['neither'])
    return cells, simultaneous, sensitivity(groups, totals)


def sensitivity(groups, totals):
    values = []
    for row in groups:
        require(set(row) == set(GROUP_KEYS))
        v = tuple(frequency(row[k]) for k in GROUP_KEYS)
        q, n, f, r, a, b, x, y = v
        require(0 < n <= q and max(f, r, a, b) <= n)
        require(r <= x <= r+q-n and b <= y <= b+q-n)
        values.append(v)
    require(len(values) == 9)
    for key, col in zip(GROUP_KEYS, zip(*values, strict=True), strict=True):
        require(sum(col) == totals[key])
    for axis, columns in [('along', (0, 1, 4)), ('right', (0, 0, 7))]:
        known = Counter({tuple(int(row[k]) for k in ('quiet_controls', 'new_warnings', 'correct')):
                         int(row['multiplicity']) for row in read(FILES[1])
                         if row['axis'] == axis and row['shift_m'] == '25'})
        require(Counter(tuple(v[j] for j in columns) for v in values) == known)
    ranges = {}
    for stage, col in [('first', 2), ('final', 4)]:
        total = totals['right_'+stage]-totals['forward_'+stage]
        gaps = [Fraction(100*(total-v[col+1]+v[col]), totals['paired']-v[1]) for v in values]
        ranges[stage] = (Fraction(100*total, totals['paired']), min(gaps), max(gaps))
    return ranges


if __name__ == '__main__':
    cells, joint, contrasts = summarize(read(TABLE), read(GROUPS))
    for k, c in cells.items():
        print(k, dict(c))
    for k, counts in joint.items():
        print(k, dict(counts))
    for k, delta in contrasts.items():
        print(k, 'right minus forward, points (pooled, omit min, max)', *(round(float(x), 2) for x in delta))
