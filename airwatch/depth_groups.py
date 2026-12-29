"""Aggregate paired metric numerators with explicit flight grouping and missing outcomes."""
from collections import defaultdict
from statistics import mean


def summarize(records):
    """Each record holds a passage, its parent seed, denominator and two sums."""
    records = list(records)
    groups = defaultdict(list)
    seed = {}
    for passage, identity, n, value, reference in records:
        if n < 0 or (n == 0 and (value or reference)) or seed.setdefault(passage, identity) != identity:
            raise ValueError('invalid support or changed flight identity')
        groups[passage].append((n, value, reference))
    effects = {}
    current = {}
    prior = {}
    for passage, group in groups.items():
        count, new, old = map(sum, zip(*group, strict=True))
        if count:
            current[passage] = new/count
            prior[passage] = old/count
            effects[passage] = (new-old)/count
    n = sum(v[2] for v in records)
    units = {seed[k] for k in effects}
    def drop(key):
        ids = {key[k] for k in effects}
        if len(ids) < 2:
            return None, None
        estimates = [mean(v for k, v in effects.items() if key[k] != j) for j in ids]
        return min(estimates), max(estimates)
    pmin, pmax = drop({k: k for k in effects})
    smin, smax = drop(seed)
    def avg(values):
        return float(mean(values)) if values else None
    def rounded(v):
        return round(v, 7) if v is not None else None
    return dict(recordings=len(records), scheduled_passages=len(groups), usable_passages=len(effects),
                usable_seeds=len(units), n=n, current=rounded(avg(current.values())),
                reference=rounded(avg(prior.values())), change=rounded(avg(effects.values())),
                pooled_change=rounded(sum(v[3]-v[4] for v in records)/n if n else None),
                lower=sum(d < 0. for d in effects.values()), higher=sum(d > 0. for d in effects.values()),
                unchanged=sum(d == 0. for d in effects.values()), omit_pass_min=rounded(pmin),
                omit_pass_max=rounded(pmax), omit_seed_min=rounded(smin), omit_seed_max=rounded(smax))
