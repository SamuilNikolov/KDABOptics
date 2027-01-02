"""Compare total and incremental warnings with common report membership."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .projection_anchors import BITS
from .projection_true_time_repeats_study import DIRECTIONS, PANEL, describe, panel_counts
from .projection_timing_selection import CONDITIONS, SCOPES, TABLE, check_selection, require


def count(mask, code):
    """Compare the same windows across all three arms, both ages and both timing rules."""
    require(mask.shape == code.shape and mask.ndim == 4 and mask.shape[:2] == (4,3) and mask.size)
    require(mask.dtype == code.dtype == np.uint8 and mask.max() < 16 and code.max() <= 2)
    require(np.array_equal(code > 0, BITS[mask] >= 2))
    match = (mask == mask[0,0]).all(axis=(0,1)) & (code[0,0] > 0)
    # This study needs the two directions to share the original control denominator.
    # An additional exclusion would change the reference population, so fail explicitly.
    require(np.array_equal(match, (mask[:,0] == mask[0,0]).all(0) & (code[0,0] > 0)))
    control = code[[0,2,1,3],0]
    quiet = match & (control == 1).all(0)
    rows = {}
    for j,axis in enumerate(DIRECTIONS[1:], 1):
        warns = code[[0,2,1,3],j] == 2
        for scope in SCOPES:
            subset = quiet if scope == 'quiet' else match
            events = warns & subset
            if scope == 'new':
                events &= control == 1
            rows[axis,scope,'matched'] = subset.sum(-1)
            for k,name in enumerate(CONDITIONS):
                rows[axis,scope,name] = events[k].sum(-1)
            # Cross-check using all four disjoint combinations of control and shifted decision.
            for k,name in enumerate(CONDITIONS):
                cells = 2*(control[k] == 2) + warns[k]
                totals = np.stack([(subset & (cells == i)).sum(-1) for i in range(4)])
                np.testing.assert_array_equal(totals.sum(0), rows[axis,scope,'matched'])
                expected = totals[1] + (totals[3] if scope == 'raw' else 0)
                np.testing.assert_array_equal(expected, rows[axis,scope,name])
            changes = events[[1,3]].astype(int)-events[[0,2]].astype(int)
            rows[axis,scope,'difference'] = (changes[1]-changes[0]).sum(-1)
    return rows


def summarize(groups):
    require(len(groups) == 9 and all(g.keys() == groups[0].keys() for g in groups))
    counts = {key: np.stack([g[key] for g in groups]) for key in groups[0]}
    total = {key: values.sum(0) for key,values in counts.items()}
    for axis in DIRECTIONS[1:]:
        for scope in SCOPES:
            n = counts[axis,scope,'matched']
            if n.shape != (9,PANEL) or not (n > 0).all():
                raise ValueError('incomplete panel or empty passage denominator')
            a,b,c,d = [counts[axis,scope,f] for f in CONDITIONS]
            diff = (d-c)-(b-a)
            np.testing.assert_array_equal(counts[axis,scope,'difference'], diff)
            total[axis,scope,'estimated_change'] = (b-a).sum(0)
            total[axis,scope,'exact_change'] = (d-c).sum(0)
            total[axis,scope,'pooled_pp'] = 100*diff.sum(0)/n.sum(0)
            total[axis,scope,'equal_pp'] = (100*diff/n).mean(0)
        for scope in ('quiet','raw'):
            delta = total[axis,scope,'pooled_pp']-total[axis,'new','pooled_pp']
            total[axis,scope+'_minus_new','pooled_pp'] = delta
    # Check saturation within each passage and panel.
    for condition in CONDITIONS:
        require(np.array_equal(counts['right','raw',condition], counts['right','raw','matched']))
    return [dict(axis=a, scope=s, measure=m, repeats=PANEL-1, scheduled=15840, **describe(values))
            for (a,s,m),values in total.items()]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh aggregate CSV only')
    args = parser.parse_args()
    rows = summarize(panel_counts(args.archives, count))
    expected = [{k:str(v) for k,v in row.items()} for row in rows]
    check_selection(expected)
    if args.write:
        with args.write.open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    with (args.write or TABLE).open(encoding='utf8') as f:
        require(list(csv.DictReader(f)) == expected)
    print('Verified', len(rows), 'timing selection rows.')
