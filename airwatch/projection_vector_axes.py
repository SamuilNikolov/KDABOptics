"""Reconcile the same first-warning fits scored on two axes from aggregate counts."""
from collections import Counter

from . import projection_vector_ellipse as prior
from .projection_vector_first import frequency, read


TABLE = 'projection_vector_axes'
ARMS = {'control': ('control', 0), 'right': ('right', 25), 'left': ('right', -25)}
POINTS = ('window', 'prefix', 'normal', 'course')
KEYS = ('row', 'stream', 'first', *POINTS, 'normal_interval', 'course_interval', 'origin')
TIMES = ('6', '10', '14')


def require(ok):
    if not ok:
        raise ValueError('incompatible first-warning projections')


def add(c, stream, outcome, n):
    t, window, prefix, normal, course, ni, ci, origin = outcome
    require(stream in ARMS and t in (*TIMES, 'quiet', 'unusable'))
    c.update(scheduled=n)
    c[t] += n
    if t not in TIMES:
        require(set(outcome[1:]) == {'-'})
        return
    c['warn'] += n
    if normal == 'U':
        require(set(outcome[1:]) == {'U'})
        c['unavailable'] += n
        return
    require(origin in ('in', 'out') and ni in ('P', 'N', 'Z'))
    c[origin] += n
    c['normal_interval', ni] += n
    if origin == 'in':
        require(ni == 'Z')
    if stream == 'control':
        require(window == prefix == normal == course == ci == '-')
        return
    require({window, prefix, normal, course, ci} <= {'P', 'N', 'Z'})
    require((ni == 'Z' or ni == normal) and (ci == 'Z' or ci == course))
    require(origin == 'out' or ci == 'Z')
    require(t != '6' or window == prefix)
    c['course_interval', ci] += n
    c['interval_pair', ni, ci] += n
    for name, value in zip(POINTS, (window, prefix, normal, course), strict=True):
        c[name, value] += n
    for name, a, b in zip(POINTS[1:], (window, prefix, normal), (prefix, normal, course), strict=True):
        c['lost', name] += n*(a == 'P' and b != 'P')
        c['gained', name] += n*(a != 'P' and b == 'P')


def summarize(rows):
    groups, _ = prior.passages(read(prior.GROUPS), prior.totals(read(prior.TABLE)))
    cells = [{arm: Counter() for arm in ARMS} for _ in groups]
    expected, actual, seen = Counter(), Counter(), set()
    for r in read(prior.TABLE):
        if r['stream'] in ARMS:
            code = r['correlated']
            ci = '-' if code == '-' or code[0] == 'X' else code[0]
            origin = '-' if code == '-' else ('out' if code[1] == '1' else 'in')
            expected[r['stream'], r['first'], r['raw'], ci, origin] += frequency(r['encounters'])
    for row in rows:
        require(set(row) == {*KEYS, 'encounters'})
        value = tuple(row[k] for k in KEYS)
        i, arm, *outcome = value
        n = frequency(row['encounters'])
        pos = frequency(i)-1
        require(0 <= pos < len(cells) and n > 0 and value not in seen and arm in ARMS)
        seen.add(value)
        add(cells[pos][arm], arm, outcome, n)
        if arm != 'left':
            t, _, _, _, course, _, ci, origin = outcome
            raw = {'P': 'C', 'N': 'I', 'Z': 'I', '-': '-', 'U': 'U'}[course]
            actual[arm, t, raw, ci, origin] += n
    require(actual == expected)
    for by_arm, g in zip(cells, groups, strict=True):
        for c in by_arm.values():
            require(c['scheduled'] == g[0] and c['unusable'] == g[0]-g[5])
            require(c['unavailable'] == 0)
        control, right = by_arm['control'], by_arm['right']
        # The right shift warned at every usable window. No other stream can warn earlier.
        for i in range(1, len(TIMES)+1):
            require(all(sum(c[t] for t in TIMES[:i]) <= sum(right[t] for t in TIMES[:i])
                        for c in by_arm.values()))
        require((control['warn'], control['out']) == g[7:9])
        require((right['warn'], right['course', 'P']) == g[5:7])
        require((right['course_interval', 'P'], right['course_interval', 'N']) == g[11:13])
    totals = {a: sum((g[a] for g in cells), Counter()) for a in ARMS}
    for arm, (axis, m) in ARMS.items():
        c = totals[arm]
        r, = (r for r in read('projection_encounter') if (r['profile'], r['clock'], r['axis'], r['shift_m'])
              == ('guarded', 'shared', axis, str(m)))
        require([c[k] for k in ('scheduled', 'unusable', 'warn')] ==
                [int(r[k]) for k in ('scheduled', 'unobserved', 'any_warning')])
        if m:
            w, = (w for w in read('projection_display_overlap')
                  if (w['profile'], w['clock'], w['shift_m']) == ('guarded', 'shared', str(m)))
            require(c['window', 'P'] <= int(w['paired'])-int(w['wrong']))
            require(c['warn']-c['window', 'P'] <= int(w['wrong']))
    return totals, cells


def omissions(totals, groups, arm):
    c = totals[arm]
    return [100*(c['lost', 'course']-g[arm]['lost', 'course'])/(c['warn']-g[arm]['warn']) for g in groups]


def report(rows):
    totals, groups = summarize(rows)
    for arm, c in totals.items():
        print(arm, 'scheduled, unusable, quiet, warned, unavailable, origin excluded',
              *(c[k] for k in ('scheduled', 'unusable', 'quiet', 'warn', 'unavailable', 'out')))
        print('normal interval P N Z', *(c['normal_interval', k] for k in 'PNZ'))
        if arm == 'control':
            continue
        for term in (*POINTS, 'course_interval'):
            print(term, 'P N Z', *(c[term, k] for k in 'PNZ'))
            if term in POINTS[1:]:
                print('lost, gained', c['lost', term], c['gained', term])
        print('Rows normal, columns course, P N Z', [[c['interval_pair', i, j] for j in 'PNZ'] for i in 'PNZ'])
        print('Reversals, omitting one passage (%)', [round(p, 3) for p in omissions(totals, groups, arm)])


if __name__ == '__main__':
    report(read(TABLE))
