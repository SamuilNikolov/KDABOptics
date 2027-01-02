"""Reconstruct the first-warning ellipse comparison from public aggregate counts."""
from collections import Counter
from fractions import Fraction

from . import projection_vector_schedule as prior
from .projection_vector_first import frequency, read


TABLE = 'projection_vector_ellipse'
GROUPS = TABLE+'_groups'
ARMS = ('control', 'forward', 'right')
RULES = ('correlated', 'three', 'independent')
KEYS = ('stream', 'first', 'raw', *RULES)
GROUP_KEYS = (*prior.GROUP_KEYS, 'control_warn',
              *(f'{rule}_{metric}' for rule in RULES for metric in
                ('control_out', 'forward_P', 'forward_N', 'right_P', 'right_N')))


def require(ok):
    if not ok:
        raise ValueError('inconsistent first-warning ellipse counts')


def cutoff(code):
    if 'W' in code:
        return str(6+4*code.index('W'))
    return 'quiet' if 'Q' in code else 'unusable'


def reference():
    expected = Counter()
    for row in read(prior.TABLE):
        prior.validate(tuple(row[k] for k in prior.KEYS))
        for arm in ARMS:
            raw = '-' if arm == 'control' else row[arm+'_fit'][0]
            expected[arm, cutoff(row[arm]), raw] += frequency(row['encounters'])
    return expected


def validate(arm, first, raw, *codes):
    """First letter gives the projection, then two bits for excluding zero and truth."""
    require(arm in ARMS and len(codes) == 3)
    if first in ('quiet', 'unusable') or raw == 'U':
        require(all(v == '-' for v in codes))
        require(raw == '-' if first in ('quiet', 'unusable') else first in ('6', '10', '14'))
        return
    require(first in ('6', '10', '14'))
    for code in codes:
        require(isinstance(code, str) and len(code) == 3 and set(code[1:]) <= {'0', '1'})
        sign, origin, truth = code
        if arm == 'control':
            require(raw == '-' and sign == 'X' and origin == truth)
        else:
            require(raw in ('C', 'I') and sign in 'PNZ')
            if sign == 'P':
                require(raw == 'C' and origin == '1')
            if sign == 'N':
                require(raw == 'I' and origin == truth == '1')
    small, large, _ = codes
    require(large[0] in (small[0], 'Z'))
    require(large[1] <= small[1] and large[2] <= small[2])


def tally(rows):
    seen, marginal = set(), Counter()
    result = {arm: Counter() for arm in ARMS}
    for row in rows:
        require(set(row) == {*KEYS, 'encounters'})
        key = tuple(row[k] for k in KEYS)
        validate(*key)
        arm, first, raw, *codes = key
        n = frequency(row['encounters'])
        require(n > 0 and key not in seen)
        seen.add(key)
        marginal[arm, first, '-' if arm == 'control' else raw] += n
        c = result[arm]
        c['scheduled'] += n
        c[first] += n
        if first in ('quiet', 'unusable'):
            continue
        c['warn'] += n
        c[raw] += n
        if raw == 'U':
            continue
        for rule, code in zip(RULES, codes, strict=True):
            c[rule, code] += n
            c[rule, code[0]] += n
            for j, field in enumerate(('origin', 'truth'), 1):
                c[rule, field] += n*int(code[j])
                if codes[0][j] != code[j]:
                    c[rule, field, 'gain' if code[j] == '1' else 'loss'] += n
            for field in ('P', 'N'):
                if (codes[0][0] == field) != (code[0] == field):
                    c[rule, field, 'gain' if code[0] == field else 'loss'] += n
    return result, marginal


def totals(rows):
    result, marginal = tally(rows)
    require(marginal == reference())
    return result


def group_values(counts):
    """Supplement the original passage margins with warning and interval counts."""
    extra = [counts['control']['warn']]
    for rule in RULES:
        extra.append(counts['control'][rule, 'origin'])
        extra.extend(counts[arm][rule, sign] for arm in ARMS[1:] for sign in 'PN')
    return extra


def passages(groups, counts):
    original = prior.passage_counts(read(prior.GROUPS))
    values = []
    for row in groups:
        require(set(row) == set(GROUP_KEYS))
        v = tuple(frequency(row[k]) for k in GROUP_KEYS)
        n, quiet, _, fw, fc, rw, rc, cw = v[:8]
        require(cw <= rw-quiet)
        for start in range(8, len(v), 5):
            out, fp, fn, rp, rn = v[start:start+5]
            require(out <= cw and fp <= fc and fn <= fw-fc and rp <= rc and rn <= rw-rc)
        require(all(x <= y for x, y in zip(v[13:18], v[8:13], strict=True)))
        values.append(v)
    require(sorted(v[:7] for v in values) == original)
    sums = tuple(map(sum, zip(*values, strict=True)))
    require(list(sums[7:]) == group_values(counts))
    return sorted(values), sums


def rates(v, rule):
    """Scheduled and warned percentages, right minus forward in percentage points."""
    n, _, _, fw, _, rw, _, cw = v[:8]
    start = 8+RULES.index(rule)*5
    out, fp, fn, rp, rn = v[start:start+5]

    def pct(a, b):
        return Fraction(100*a, b) if b else None

    def compare(x, y):
        return x, y, None if x is None or y is None else y-x

    return (pct(out, n), pct(out, cw), *compare(pct(fp, n), pct(rp, n)),
            *compare(pct(fp, fw), pct(rp, rw)), *compare(pct(fn, fw), pct(rn, rw)))


def sensitivity(values, sums, rule):
    left = [rates(tuple(x-y for x, y in zip(sums, v, strict=True)), rule) for v in values]
    return [(v, min(col), max(col)) if None not in col else (v, None, None)
            for v, col in zip(rates(sums, rule), zip(*left, strict=True), strict=True)]


def report(rows, groups):
    counts = totals(rows)
    values, sums = passages(groups, counts)
    for arm, c in counts.items():
        print(arm, {k: c[k] for k in ('scheduled', 'unusable', 'quiet', 'warn', 'U', 'C', 'I')})
        for rule in RULES:
            fields = ('origin',) if arm == 'control' else ('P', 'N', 'Z', 'origin', 'truth', 'P10', 'P11')
            print(rule, {k: c[rule, k] for k in fields})
            if rule != RULES[0]:
                print('gain/loss', {k: (c[rule, k, 'gain'], c[rule, k, 'loss'])
                                    for k in fields if k in ('P', 'N', 'origin', 'truth')})
    for rule in RULES:
        print(rule, 'control per scheduled/warned, positive F/R/gap per scheduled then warned, negative per warned')
        for part in sensitivity(values, sums, rule):
            print(*(f'{float(v):.2f}' if v is not None else 'undefined' for v in part))


if __name__ == '__main__':
    report(read(TABLE), read(GROUPS))
