"""Fixed-design Gaussian calculations for the component and ellipse comparison."""
from collections import Counter
from math import ceil, erf, floor, isfinite, log, sqrt
from statistics import NormalDist

from . import projection_vector_support as prior
from .projection_vector_first import frequency, read
from .projection_vector_followup import line, rate
from .projection_vector_support import check_counts, classify


TABLE = 'projection_vector_component'
WIDTHS = TABLE+'_widths'
KEYS = ('row', 'control_warn', 'fit', 'region')
FIELDS = (*prior.FIELDS, 'same_point', 'same_both')
FITS = ('ordinary', 'generalized')
REGIONS = ('ellipse', 'component')
MULTIPLIER = {'ellipse': sqrt(-2*log(.05)), 'component': NormalDist().inv_cdf(.975)}
ROUNDING = .0005  # Minimum and median are released to the nearest millimeter.


def band(error, sd, region):
    if not isfinite(sd) or sd <= 0 or region not in MULTIPLIER:
        raise ValueError('invalid component model')
    width = sd*MULTIPLIER[region]
    return classify(error, width), width


def probability(sd, region):
    """Fixed design and a centered Gaussian error, before any selection."""
    if not isfinite(sd) or sd <= 0 or region not in MULTIPLIER:
        raise ValueError('invalid component model')
    return erf(max(0., 25/sd-MULTIPLIER[region])/sqrt(2))


def peak_range(low, region):
    """Bounds due to rounding of a reported minimum half width alone."""
    if not isfinite(low) or low <= ROUNDING or region not in MULTIPLIER:
        raise ValueError('invalid minimum half width')
    return tuple(probability((low+offset)/MULTIPLIER[region], region)
                 for offset in (ROUNDING, -ROUNDING))


def require(ok):
    if not ok:
        raise ValueError('incompatible component comparison')


def validate(block, reference):
    """Check all four configurations within one passage and control stratum."""
    require(len(block) == 4)
    for fit in FITS:
        a, b = (block[fit, r] for r in REGIONS)
        for c in (a, b):
            check_counts(c)
            require(c['n'] == reference['n'])
        for key in ('point', 'right', 'same_point'):
            require(a[key] == b[key])
        for key in ('rp', 'rn', 'lp', 'ln', 'miss', 'miss_both', 'both', 'same_both'):
            require(a[key] <= b[key])
        for key in ('wide', 'point_wide'):
            require(a[key] >= b[key])
        require(a['wide']-a['point_wide'] >= b['wide']-b['point_wide'])
    for rule in REGIONS:
        a, b = (block[fit, rule] for fit in FITS)
        require(b['wide'] <= a['wide'])
        for key in ('point', 'both'):
            shared = a['same_'+key]
            require(shared == b['same_'+key])
            require(a[key]+b[key]-a['n'] <= shared <= min(a[key], b[key]))
        require(a['same_both'] <= a['same_point'])
    baseline = block['ordinary', 'ellipse']
    require(all(baseline[k] == reference[k] for k in prior.FIELDS))


def summarize(rows, summaries):
    src = read(prior.TABLE)
    totals, _, groups = prior.summarize(src)
    limits = prior.widths(read(prior.WIDTHS), totals)[8, 'nominal']
    base = {(int(r['row']), int(r['control_warn'])): {k: int(r[k]) for k in prior.FIELDS}
            for r in src if int(r['delay']) == 8 and r['rule'] == 'nominal'}
    cells = {key: {} for key in base}
    for r in rows:
        require(set(r) == {*KEYS, *FIELDS})
        key = frequency(r['row']), frequency(r['control_warn'])
        m = r['fit'], r['region']
        require(key in cells and m[0] in FITS and m[1] in REGIONS and m not in cells[key])
        cells[key][m] = Counter({k: frequency(r[k]) for k in FIELDS})
    for key, block in cells.items():
        validate(block, base[key])

    def aggregate(predicate):
        blocks = [v for k, v in cells.items() if predicate(*k)]
        return {(f, r): sum((b[f, r] for b in blocks), Counter()) for f in FITS for r in REGIONS}

    pooled = aggregate(lambda i, flag: True)
    controls = aggregate(lambda i, flag: flag)
    panels = [aggregate(lambda i, flag: i == j) for j in range(1, len(groups)+1)]
    scheduled = [g[8, 'nominal']['scheduled'] for g in groups]
    widths = {}
    for r in summaries:
        require(set(r) == {'fit', 'region', 'n', 'minimum_m', 'median_m'})
        key = r['fit'], r['region']
        require(key in pooled and key not in widths)
        c = pooled[key]
        require(frequency(r['n']) == c['n'])
        low, mid = (float(r[k]) for k in ('minimum_m', 'median_m'))
        require(isfinite(mid) and 0 < low <= mid)
        require(low >= 25 if c['wide'] == c['n'] else low <= 25)
        if 2*c['wide'] != c['n']:
            require(mid >= 25 if 2*c['wide'] > c['n'] else mid <= 25)
        widths[key] = low, mid
    require(widths.keys() == pooled.keys() and widths['ordinary', 'ellipse'] == limits)
    ratio = MULTIPLIER['component']/MULTIPLIER['ellipse']
    for fit in FITS:
        for x, y in zip(*(widths[fit, r] for r in REGIONS), strict=True):
            require(abs(y-ratio*x) <= ROUNDING*(1+ratio))
    for region in REGIONS:
        for x, y in zip(*(widths[f, region] for f in FITS), strict=True):
            require(y <= x)
    return pooled, controls, panels, scheduled, widths


def omitted(panels, key):
    """Fraction supported among updates after deleting a passage."""
    total = sum((g[key] for g in panels), Counter())
    values = [(total['both']-g[key]['both'])/(total['n']-g[key]['n']) for g in panels]
    return min(values), max(values)


def lines(data):
    pooled, controls, panels, scheduled, widths = data
    for (fit, region), c in pooled.items():
        low, mid = widths[fit, region]
        a, b = peak_range(low, region)
        yield line([fit.title(), region.title(), f'{low:.3f}', f'{mid:.3f}', c['n']-c['wide'],
                    c['point'], c['both'], rate(c['both'], c['n']), rate(c['both'], sum(scheduled)),
                    f'{floor(a*10000)/100:.2f}–{ceil(b*10000)/100:.2f}' if b else '0'])
    for (fit, region), c in pooled.items():
        u = controls[fit, region]
        yield line([fit.title(), region.title(), c['rp'], c['rn'], c['lp'], c['ln'],
                    c['miss'], c['miss_both'], u['point'], u['both'], u['miss']])
    for region in REGIONS:
        a, b = (pooled[fit, region] for fit in FITS)
        yield line([region.title(), *[c[k]-c['same_'+k] for k in ('point', 'both') for c in (b, a)]])
    for i, g in enumerate(panels, 1):
        yield line([i, scheduled[i-1], g['ordinary', 'ellipse']['n'], *[g[k]['both'] for k in pooled]])


def report(rows, summaries):
    data = summarize(rows, summaries)
    print(*lines(data), sep='\n')
    for key in data[0]:
        lo, hi = omitted(data[2], key)
        print(*key, 'omissions among updates', f'{100*lo:.3f}% to {100*hi:.3f}%')


if __name__ == '__main__':
    report(read(TABLE), read(WIDTHS))
