"""Read the existing retiming archive one recording at a time. Emit aggregate counts only."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import file_digest
import json
from math import hypot
from pathlib import Path
import sqlite3
from statistics import mean
import zlib

import numpy as np

from .projection_frame_support import ARMS, OUTCOMES, RADII, check, read, require, ticks


def unpack(blob, dtype, *shape):
    return np.frombuffer(zlib.decompress(blob), dtype=dtype).reshape(shape)


def direct(slots, mask, delta, radius, response, same, nfixed, persistent):
    """Reconstruct forward events and intersect literal report/frame sets."""
    # Odd tick j represents the open region (j-1,j+1). Include an even tick only on contact.
    use = [j+6 for j in range(-6, 7) if (1000*abs(j) <= 240*radius if j % 2 == 0
                                         else 1000*(abs(j)-1) < 240*radius)]
    for w in range(288):
        bits = int(mask[6, 0, w])
        def event(j):
            return (int(mask[j, 0, w]).bit_count() >= 2 and mask[j, 0, w] == mask[j, 2, w]
                    and hypot(*delta[j, 0, w]) < 5 <= hypot(*delta[j, 2, w]))
        initial = event(6)
        require(initial == response[6, 2, w])
        if not initial:
            continue
        memberships = [int(mask[j, a, w]) for a in (0, 2) for j in use]
        pairs = [{(k, int(slots[j, w, k])) for k in range(4) if int(mask[j, a, w]) & 1 << k}
                 for a in (0, 2) for j in use]
        require((set(memberships) == {bits}) == same[2, w])
        require(len(set.intersection(*pairs)) == nfixed[2, w])
        require(all(event(j) for j in use) == persistent[2, w])


def observations(blobs):
    s, reason, d, m = blobs
    slots = unpack(s, '<i2', 13, 288, 4)
    require(np.array_equal(slots >= 0, unpack(reason, 'u1', 13, 288, 4) == 0))
    mask = unpack(m, 'u1', 13, 5, 288)
    delta = unpack(d, '<f8', 13, 5, 288, 2)
    require(mask.max() <= 15)
    used = (mask[..., None] & (1 << np.arange(4))) != 0
    require(not np.any(used & (slots[:, None] < 0)))
    usable = used.sum(-1) >= 2
    require(np.array_equal(np.isfinite(delta).all(-1), usable))
    require(np.isnan(delta[~usable]).all())
    return slots, mask, delta, used, usable


def tabulate(group, blobs, counts, totals, affected):
    slots, mask, delta, used, usable = observations(blobs)
    matched = usable & (mask == mask[:, :1])
    warn = np.linalg.norm(delta, axis=-1) >= 5
    response = matched & warn & ~warn[:, :1]
    response[:, 0] = warn[:, 0]
    totals.update({(a, j-6): int(response[j, a].sum()) for j, a in np.ndindex(13, 5)})
    for radius in RADII:
        indices = np.array(ticks(radius)) + 6
        same = (mask[indices] == mask[6]).all(0)
        same = same & same[:1]
        fixed = (slots[indices] == slots[6]).all(0)
        common = (used[indices] & used[indices, :1]).all(0)
        nfixed = (common & fixed).sum(-1)
        unchanged = same & (nfixed == used[6].sum(-1))
        persistent = response[indices].all(0)
        support = matched[indices].all(0)
        control = warn[indices, 0].any(0)
        result = np.where(persistent, 0, np.where(~support, 1, np.where(control, 2, 3)))
        result[0] = np.where(persistent[0], 0, np.where(~support[0], 1, 3))
        require(not np.any(response[6] & unchanged & ~persistent))
        lost = response[6] & ~persistent & same & (nfixed >= 2)
        direct(slots, mask, delta, radius, response, same, nfixed, persistent)
        for a in range(5):
            affected[a, radius][group] += int(lost[a].sum())
            for w in np.flatnonzero(response[6, a]):
                cell = counts[a, radius, 'same' if same[a, w] else 'changed', int(nfixed[a, w])]
                cell['nominal'] += 1
                cell[OUTCOMES[result[a, w]]] += 1
                cell['all_fixed'] += int(unchanged[a, w])


def recordings(db, stop):
    metadata = {k: json.loads(v) for k, v in db.execute('SELECT key,value FROM meta')}
    require(metadata['study'] == 'projection_retiming_v1')
    settings = metadata['settings']
    require(settings['arms'] == [list(v) for v in ARMS] and settings['cut'] == 5
            and settings['offsets'] == list(range(-6, 7)) and settings['ticks_per_s'] == 240)
    for stem in ('projection_retiming', 'projection_retiming_study', 'report_projection'):
        with Path(__file__).with_name(stem+'.py').open('rb') as f:
            require(file_digest(f, 'sha256').hexdigest() == metadata['hashes'][stem])
    seen = set()
    for signature, group, *blobs in db.execute(
            "SELECT signature,passage,slots,reason,delta,mask FROM views JOIN comparisons USING(id) "
            "WHERE profile='guarded' AND clock='shared' ORDER BY id"):
        stop()
        require(signature not in seen)
        seen.add(signature)
        yield group, blobs
    require(len(seen) == 55)


def study(db, stop):
    counts, totals, affected = defaultdict(Counter), Counter(), defaultdict(Counter)
    groups = Counter()
    for group, blobs in recordings(db, stop):
        groups[group] += 288
        tabulate(group, blobs, counts, totals, affected)
    require(len(groups) == 9)
    rows = []
    parent = read('projection_retiming')
    for a, (axis, shift) in enumerate(ARMS):
        ref, = [v for v in parent if (v['profile'], v['clock'], v['axis'], int(v['shift_m']))
                == ('guarded', 'shared', axis, shift)]
        require(all(totals[a, j] == int(ref[f'events_{j:+d}']) for j in range(-6, 7)))
        for r in RADII:
            common = dict(axis=axis, shift_m=shift, radius_ms=r, scheduled=sum(groups.values()),
                          passages=len(groups))
            summary = Counter()
            def append(membership, fixed, cell, *stats):
                names = ('affected_passages', 'pooled_pct', 'equal_pct', 'omit_low_pct', 'omit_high_pct')
                rows.append(dict(common, membership=membership, fixed=str(fixed),
                                 **{k: cell[k] for k in ('nominal', 'all_fixed', *OUTCOMES)},
                                 **dict(zip(names, stats or ('',)*len(names), strict=True))))
            for membership in ('same', 'changed'):
                for n in range(5):
                    cell = counts[a, r, membership, n]
                    append(membership, n, cell)
                    if membership == 'same' and n >= 2:
                        summary.update(cell)
            lost = affected[a, r]
            require(sum(lost.values()) == summary['nominal']-summary['persistent'])
            rates = [100*lost[k]/size for k, size in groups.items()]
            omitted = [mean(rates[:i]+rates[i+1:]) for i in range(len(rates))]
            append('same', '2+', summary, sum(x > 0 for x in rates),
                   *(round(x, 6) for x in (100*sum(lost.values())/sum(groups.values()),
                                           mean(rates), min(omitted), max(omitted))))
    check(rows, parent)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    args = parser.parse_args()
    def stop():
        if any((d/'STOP').exists() for d in [args.archive.parent, *args.stop_dir]):
            raise InterruptedError('stop requested')
    stop()
    if args.output.exists() or args.output.suffix != '.csv':
        parser.error('fresh CSV path required')
    db = sqlite3.connect(args.archive.resolve().as_uri()+'?mode=ro', uri=True)
    try:
        rows = study(db, stop)
    finally:
        db.close()
    stop()
    with args.output.open('x', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
