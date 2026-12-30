"""Evaluate the frozen and calibrated image-plane thresholds on identical report draws."""
import json

import numpy as np

from .distinct_study import read
from .projection_thresholds import grouped, qualify, report_audit, train
from .report_projection import CASES, CLOCKS, CUT, LEVELS
from .trial_archive import execute, inherit
from .turn_study import pack, unpack

DDL = """
CREATE TABLE folds(profile TEXT,seed TEXT,cut REAL,contributors TEXT,support INTEGER,
 PRIMARY KEY(profile,seed)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER,clock TEXT,axis TEXT,shift INTEGER,rule TEXT,cut REAL,
 alerts BLOB,suspect BLOB,PRIMARY KEY(id,clock,axis,shift,rule)) WITHOUT ROWID;
CREATE TABLE deletions(profile TEXT,clock TEXT,axis TEXT,shift INTEGER,rule TEXT,
 omitted INTEGER,coverage REAL,yield REAL,response REAL,
 PRIMARY KEY(profile,clock,axis,shift,rule,omitted)) WITHOUT ROWID;
CREATE TABLE limits(profile TEXT,clock TEXT,axis TEXT,sign INTEGER,rule TEXT,
 pooled INTEGER,balanced INTEGER,PRIMARY KEY(profile,clock,axis,sign,rule)) WITHOUT ROWID;
"""
PROFILES = ('bundled', 'guarded')
RULES = ('fixed', 'train99')


def panel(src, profile, clock):
    data = {}
    for i, axis, m, x, mask in src.execute("""SELECT id,axis,shift,delta,pairs FROM trials
             JOIN views USING(id) WHERE profile=? AND clock=? ORDER BY signature""", (profile, clock)):
        data.setdefault((axis, m), []).append((i, np.linalg.norm(unpack(x, (288, 2), '<f8'), axis=1),
                                               unpack(mask, (288,), 'u1')))
    views = list(src.execute("""SELECT id,signature,seed,passage,audit FROM views JOIN checks USING(id)
                  WHERE profile=? AND clock=? ORDER BY signature""", (profile, clock)))
    ids, signatures, seeds, passages, tags = zip(*views)
    if len(set(signatures)) != 55 or len(set(passages)) != 9 or len(set(seeds)) != 5:
        raise ValueError('incomplete selection grid')
    audit = np.stack([unpack(tag, (288, 4), 'u1') for tag in tags])
    result = {}
    for key in CASES:
        order, scores, mask = zip(*data[key])
        if order != ids:
            raise ValueError('wrong recording order')
        result[key] = np.stack(scores), np.stack(mask)
    return ids, signatures, np.asarray(seeds), np.asarray(passages), audit, result


def finite(value):
    return float(value) if np.isfinite(value) else None


def schedule(db, profile, clock, rule, bundle, cuts, other, other_cuts):
    ids, signatures, _, group, labels, result = bundle
    if signatures != other[1] or not np.array_equal(group, other[3]):
        raise ValueError('unpaired profiles')
    stats, rates = {}, {}
    for axis, m in CASES:
        key = axis, m
        x, mask = result[key]
        y, second_mask = other[-1][key]
        usable, call = np.isfinite(x), x >= cuts[:, None]
        other_use, other_call = np.isfinite(y), y >= other_cuts[:, None]
        suspect = report_audit(mask, labels)
        if (suspect & ~usable).any():
            raise ValueError('bad audit mask')
        if not m:
            reference, base_call, baseline = usable, call, mask
        paired = usable & reference & (mask == baseline)
        joint = usable & other_use & (mask == second_mask)
        db.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?)',
            ((i, clock, axis, m, rule, float(cuts[j]), pack(call[j], 'u1'), pack(suspect[j], 'u1'))
             for j, i in enumerate(ids)))
        measures = grouped(usable, call, group)
        db.executemany('INSERT INTO deletions VALUES (?,?,?,?,?,?,?,?,?)',
           ((profile, clock, axis, m, rule, int(p), *map(finite, row)) for p, row in
            zip(sorted(set(group)), measures[1:], strict=True)))
        summary = dict(profile=profile, clock=clock, rule=rule, axis=axis, shift_m=m, recordings=len(ids),
            passages=len(set(group)), scheduled=x.size, available=int(usable.sum()), warnings=int(call.sum()),
            paired=int(paired.sum()), gained=int((paired & call & ~base_call).sum()),
            cleared=int((paired & ~call & base_call).sum()), suspect=int(suspect.sum()),
            suspect_warnings=int((suspect & call).sum()), same_reports=int(joint.sum()),
            own_only_warning=int((joint & call & ~other_call).sum()),
            other_only_warning=int((joint & ~call & other_call).sum()))
        for j, k in enumerate(('coverage', 'yield', 'response')):
            z = measures[1:, j]
            summary['balanced_'+k] = finite(measures[0, j])
            summary['omit_low_'+k] = finite(z.min())
            summary['omit_high_'+k] = finite(z.max())
        stats[key] = summary
        rates[key] = ((usable.mean(), call.sum()/usable.sum() if usable.any() else np.nan),
                      (measures[0, 0], measures[0, 2]))
    limits = {}
    for axis in ('along', 'right'):
        for sign in (-1, 1):
            values = [qualify(LEVELS, [rates[axis, sign*m][j] for m in LEVELS],
                              rates['control', 0][j][1]) for j in (0, 1)]
            db.execute('INSERT INTO limits VALUES (?,?,?,?,?,?,?)', (profile, clock, axis, sign, rule, *values))
            limits[axis, sign] = values
    for (axis, m), r in stats.items():
        limit = limits.get((axis, 1 if m > 0 else -1), (None, None))
        r['pooled_min_m'], r['balanced_min_m'] = limit
        yield r


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src:
        inherit(db, src, 'report_projection_v1',
                dict(quantile=.99, interpolation='higher', cut=CUT, rules=RULES, numpy=np.__version__,
                     target=.90, min_coverage=2./3., max_false=.05),
                ('turn_study', 'report_projection', 'report_projection_study'))
        thresholds = {}
        order = {}
        for profile in PROFILES:
            stop()
            ids, signatures, seed, _, _, data = panel(src, profile, 'shared')
            order[profile] = signatures
            cuts = np.full(len(seed), np.nan)
            for held in sorted(set(seed)):
                q, idx, n = train(data['control', 0][0], seed, held)
                cuts[seed == held] = q
                db.execute('INSERT INTO folds VALUES (?,?,?,?,?)',
                    (profile, str(held), q, json.dumps([ids[j] for j in idx]), n))
            thresholds[profile] = dict(fixed=np.full(len(seed), CUT), train99=cuts)
        for clock in CLOCKS:
            stop()
            data = [panel(src, p, clock) for p in PROFILES]
            for j, profile in enumerate(PROFILES):
                if order[profile] != data[j][1]:
                    raise ValueError('changed membership')
                for rule in RULES:
                    stop()
                    rows.extend(schedule(db, profile, clock, rule, data[j], thresholds[profile][rule],
                                         data[1-j], thresholds[PROFILES[1-j]][rule]))
            db.commit()
    if len(rows) != 528 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 29040:
        raise ValueError('incomplete threshold panel')


if __name__ == '__main__':
    execute(__doc__, 'projection_thresholds_v1', ('source',),
            ('projection_thresholds', 'projection_thresholds_study', 'report_projection',
             'report_projection_study', 'turn_study'), run)
