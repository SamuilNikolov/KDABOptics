"""First-warning direction with the scheduled, warned and paired populations kept separate."""
from collections import Counter
from fractions import Fraction

from . import projection_vector_first as prior
from .projection_vector_first import frequency, read
from .projection_vector_sign import parent


TABLE = 'projection_vector_schedule'
GROUPS = TABLE+'_groups'
KEYS = ('control', 'forward', 'right', 'forward_fit', 'right_fit')
GROUP_KEYS = ('scheduled', 'quiet_complete', 'paired', 'forward_warn', 'forward_correct',
              'right_warn', 'right_correct')
ORDER = ('earlier', 'same', 'later', 'absent')
ARMS = (('control', 0), ('along', 25), ('right', 25))


def require(ok):
    if not ok:
        raise ValueError('inconsistent full schedule direction counts')


def group_values(c, f, r, a, b):
    return (1, int(c == 'QQQ'), int(c == 'QQQ' and 'W' in f and 'W' in r),
            int('W' in f), int(a[0] == 'C'), int('W' in r), int(b[0] == 'C'))


def validate(key):
    c, f, r, a, b = key
    require(all(isinstance(x, str) and len(x) == 3 and set(x) <= set('XSQW') for x in (c, f, r)))
    require(all(x.replace('Q', 'W') == r for x in (c, f)))
    for code, signs in ((f, a), (r, b)):
        if 'W' not in code:
            require(signs == '--')
            continue
        require(isinstance(signs, str) and len(signs) == 2 and set(signs) <= set('CIU'))
        if 'S' not in code[:code.index('W')]:
            require(signs[0] == signs[1])
    if f.find('W') == r.find('W'):
        require(all((x == 'U') == (y == 'U') for x, y in zip(a, b)))


def tally(out, control, code, signs, n):
    used = code.count('Q')+code.count('W')
    k = code.count('W')
    out['scheduled'] += n
    out['no_pair'] += n*code.count('X')
    out['singleton'] += n*code.count('S')
    out[f'seen{used}_warn{k}'] += n
    out['blocks_usable'] += n*used
    out['blocks_warned'] += n*k
    out['blocks_new'] += n*sum(x == 'Q' and y == 'W' for x, y in zip(control, code))
    out['blocks_cleared'] += n*sum(x == 'W' and y == 'Q' for x, y in zip(control, code))
    out['complete' if used == 3 else 'incomplete' if used else 'unobserved'] += n
    if not k:
        out['quiet_observed'] += n*bool(used)
        out['matched_cleared'] += n*('W' in control)
        return
    out['any_warning'] += n
    out['complete_warning' if used == 3 else 'incomplete_warning'] += n
    out['matched_both' if 'W' in control else 'matched_new'] += n
    out['full_new'] += n*(control == 'QQQ')
    if signs is None:
        return
    i, j = control.find('W'), code.index('W')
    order = 'absent' if i < 0 else 'earlier' if i < j else 'same' if i == j else 'later'
    out[order] += n
    out[order+'_correct'] += n*(signs[0] == 'C')
    out[signs[0]] += n
    out['through_'+str(6+4*j)] += n
    out['complete_correct' if used == 3 else 'partial_correct'] += n*(signs[0] == 'C')
    if 'S' in code[:j]:
        out['isolated'] += n
        out[signs] += n
    out['without_isolated'] += n*(signs[1] == 'C')


def paired_at_warning(c, f, r, a, b):
    """Partition the common warned sample by availability and the control outcome."""
    if 'W' not in f or 'W' not in r:
        return None
    return ('partial' if set(c) & {'X', 'S'} else 'complete',
            'warned' if 'W' in c else 'quiet', a[0]+b[0])


def omissions(groups, expected):
    def rates(row):
        n, _, _, fw, fc, rw, rc = row
        j, k = Fraction(100*fc, n), Fraction(100*rc, n)
        x, y = Fraction(100*fc, fw), Fraction(100*rc, rw)
        return j, k, k-j, x, y, y-x

    values = []
    for row in groups:
        require(set(row) == set(GROUP_KEYS))
        v = tuple(frequency(row[k]) for k in GROUP_KEYS)
        n, quiet, paired, fw, fc, rw, rc = v
        require(n > 0 and n % 96 == 0 and 0 < paired <= quiet <= rw <= n)
        require(0 <= fc <= fw <= rw and paired <= fw and 0 <= rc <= rw)
        values.append(v)
    original = Counter((int(r['quiet']), int(r['paired'])) for r in read(prior.GROUPS))
    require(len(values) == 9 and Counter(v[1:3] for v in values) == original)
    require(tuple(map(sum, zip(*values))) == tuple(expected))
    leave = [rates([t-x for t, x in zip(expected, row)]) for row in values]
    return [(v, min(g), max(g)) for v, g in zip(rates(expected), zip(*leave), strict=True)]


def summarize(rows, groups):
    counts = [Counter() for _ in ARMS]
    seen, together, selected, matched = set(), Counter(), Counter(), Counter()
    by_selection = Counter()
    expected = [0]*len(GROUP_KEYS)
    for row in rows:
        require(set(row) == {*KEYS, 'encounters'})
        key = tuple(row[k] for k in KEYS)
        validate(key)
        n = frequency(row['encounters'])
        require(n > 0 and key not in seen)
        seen.add(key)
        c, f, r, a, b = key
        for counter, code, signs in zip(counts, (c, f, r), (None, a, b), strict=True):
            tally(counter, c, code, signs, n)
        for i, v in enumerate(group_values(*key)):
            expected[i] += v*n
        pair = paired_at_warning(*key)
        if pair:
            by_selection[pair] += n
            together[a[0]+b[0]] += n
            if c == 'QQQ':
                selected[a[0]+b[0]] += n
        if c == 'QQQ':
            matched[f.find('W')+1, a[0], b[0]] += n
    # Compare every support and warning count with the original disjoint-window analysis.
    base = read('projection_encounter')
    support = Counter()
    for row in read('projection_epoch_support'):
        if row['clock'] == 'shared' and row['group'] == 'cell':
            support[int(row['pairs'])] += int(row['windows'])
    require(counts[0]['no_pair'] == support[0] and counts[0]['singleton'] == support[1])
    for axis, counter in zip(ARMS, counts, strict=True):
        row = parent(base, *axis)
        for name in ('scheduled', 'any_warning', 'unobserved', 'incomplete', 'complete', 'complete_warning',
                     'incomplete_warning', 'blocks_usable', 'blocks_warned', 'blocks_new', 'blocks_cleared',
                     'matched_new', 'matched_both', 'matched_cleared', 'full_new',
                     *(f'seen{i}_warn{j}' for i in range(4) for j in range(i+1))):
            require(counter[name] == int(row[name]))
    for counter in counts[1:]:
        require(counter['any_warning'] == sum(counter[k] for k in ORDER))
        require(counter['C'] == sum(counter[k+'_correct'] for k in ORDER))
        require(counter['C']+counter['I']+counter['U'] == counter['any_warning'])
    previous = read(prior.TABLE)
    _, earlier, _ = prior.summarize(previous, read(prior.GROUPS))
    check = Counter()
    for row in previous:
        w = int(row['forward_window'])
        a = row['forward_signs'][w-1] if w else '-'
        check[w, a, row['right_signs'][0]] += int(row['encounters'])
    require(matched == check and selected == earlier['own'])
    require(sum(together.values()) == counts[1]['any_warning'])
    require(sum(by_selection.values()) == sum(together.values()))
    return counts, together, by_selection, omissions(groups, expected)


def report(rows, groups):
    counts, paired, by_selection, ranges = summarize(rows, groups)
    for (axis, _), c in zip(ARMS, counts, strict=True):
        print(axis, {k: v for k, v in c.items() if not k.startswith('seen')})
    print('Both warned', dict(paired))
    print('By coverage, control, signs', dict(by_selection))
    for k, row in zip(('scheduled forward', 'scheduled right', 'difference', 'warned forward',
                       'warned right', 'difference'), ranges, strict=True):
        print(k, *(f'{float(v):.2f}' for v in row))


if __name__ == '__main__':
    report(read(TABLE), read(GROUPS))
