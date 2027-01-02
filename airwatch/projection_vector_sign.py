"""Reconcile encounter warnings and the signs of fitted horizontal displacements."""
from itertools import product

from .projection_frame_support import read


AXES = ('along', 'right')
BITS = ('control_warn', 'positive_warn', 'negative_warn', 'positive_correct', 'negative_correct')
KEYS = tuple(product((0, 1), repeat=len(BITS)))
FILES = ('projection_vector_sign', 'projection_vector_sign_groups')
PAIRED = 'projection_vector_sign_paired'


def require(ok):
    if not ok:
        raise ValueError('incompatible direction and warning counts')


def parent(rows, axis, shift):
    row, = (r for r in rows if (r['profile'], r['clock'], r['axis'], int(r['shift_m']))
            == ('guarded', 'shared', axis, shift))
    return row


def grouped_rates(groups, axis, shift, new, correct, quiet):
    sizes, omitted = [], []
    seen = set()
    for r in groups:
        if (r['axis'], int(r['shift_m'])) != (axis, shift):
            continue
        key = tuple(int(r[k]) for k in ('quiet_controls', 'new_warnings', 'correct'))
        q, n, k = key
        m = int(r['multiplicity'])
        require(0 <= k <= n <= q <= quiet and 1 <= m <= 9 and key not in seen)
        seen.add(key)
        sizes.extend([key]*m)
    require(len(sizes) == 9)
    require(tuple(map(sum, zip(*sizes))) == (quiet, new, correct))
    for _, n, k in sizes:
        if n < new:
            omitted.append((correct-k)/(new-n))
    require(len(omitted) == 9)
    return dict(contributing=sum(n > 0 for _, n, _ in sizes), low=min(omitted), high=max(omitted),
                sizes=sorted(q for q, _, _ in sizes))


def calculate(rows, groups, encounters, vectors):
    """All rates are conditional on the original complete and matched replays."""
    require({r['axis'] for r in rows} == set(AXES))
    require({(r['axis'], int(r['shift_m'])) for r in groups} == set(product(AXES, (25, -25))))
    base = parent(encounters, 'control', 0)
    n = int(base['complete'])
    quiet = int(base['full_quiet_control'])
    require(n + int(base['unobserved']) + int(base['incomplete']) == int(base['scheduled']))
    require(n == quiet + int(base['complete_warning']))
    result = {}
    sizes = None
    for axis in AXES:
        freq = {}
        for r in rows:
            if r['axis'] != axis:
                continue
            key = tuple(int(r[k]) for k in BITS)
            count = int(r['encounters'])
            require(key not in freq and count >= 0)
            require(not count or any(key[3:]))
            freq[key] = count
        require(set(freq) == set(KEYS) and sum(freq.values()) == n)
        def total(*conditions):
            return sum(value for key, value in freq.items()
                       if all(key[j] == state for j, state in conditions))
        require(total((0, 0)) == quiet)
        both = total((3, 1), (4, 1))
        for j, shift in enumerate((25, -25), 1):
            e = parent(encounters, axis, shift)
            v = parent(vectors, axis, shift)
            require(all(int(e[k]) == n for k in ('complete', 'matched_full')))
            require(all(int(v[k]) == n for k in ('matched', 'complete', 'estimated', 'direction_defined')))
            require(float(v['max_spread_m']) == 0 and int(v['singular']) == 0)
            require(int(e['full_quiet_control']) == quiet)
            for control, warning, field in ((0, 0, 'full_quiet'), (0, 1, 'full_new'),
                                            (1, 0, 'full_cleared'), (1, 1, 'full_both')):
                require(total((0, control), (j, warning)) == int(e[field]))
            new = total((0, 0), (j, 1))
            right = total((0, 0), (j, 1), (j+2, 1))
            all_right = total((j+2, 1))
            require(all_right == int(v['correct_half']))
            rates = grouped_rates(groups, axis, shift, new, right, quiet)
            axis_sizes = rates.pop('sizes')
            if sizes is None:
                sizes = axis_sizes
            require(axis_sizes == sizes)
            result[axis, shift] = dict(complete=n, quiet=quiet, new=new, correct_new=right,
                                       correct_quiet=total((0, 0), (j+2, 1)), correct=all_right,
                                       both=both, both_quiet=total((0, 0), (3, 1), (4, 1)),
                                       both_new=total((0, 0), (j, 1), (3, 1), (4, 1)), **rates)
        require(sum(result[axis, signed]['correct'] for signed in (25, -25)) == n+both)
    return result


def published():
    fits = [r for r in read('projection_vector') if r['fit'] == 'encounters']
    return calculate(*(read(k) for k in FILES), read('projection_encounter'), fits)


def paired(rows, data):
    """Same initial control, same two positive shifts. Require all rightward trials to warn."""
    f, r = data['along', 25], data['right', 25]
    require(f['quiet'] == r['quiet'] == r['new'])
    counts = {}
    for row in rows:
        key = tuple(int(row[k]) for k in ('forward_warn', 'forward_correct', 'right_correct'))
        require(key not in counts and int(row['encounters']) >= 0)
        counts[key] = int(row['encounters'])
    require(set(counts) == set(product((0, 1), repeat=3)))
    require(sum(counts.values()) == f['quiet'])
    require(sum(n*a for (_, a, _), n in counts.items()) == f['correct_quiet'])
    require(sum(n*b for (_, _, b), n in counts.items()) == r['correct_quiet'])
    neither, only_r, only_f, both = (counts[1, a, b] for a, b in product((0, 1), repeat=2))
    require(neither+only_r+only_f+both == f['new'] and only_f+both == f['correct_new'])
    return dict(n=f['new'], forward=only_f+both, right=only_r+both, both=both,
                only_forward=only_f, only_right=only_r, neither=neither)


if __name__ == '__main__':
    data = published()
    for key, stats in data.items():
        print(*key, stats)
    print('Common warnings', paired(read(PAIRED), data))
