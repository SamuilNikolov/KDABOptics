"""Rotate the axes of a simulated displacement while preserving the original optical observations."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from fractions import Fraction
import json
from math import cos, radians, sin
from pathlib import Path
import sqlite3

from .projection_pick import ROOT, read, unpack
from .projection_recorded import ARMS, TABLE as BASE, summarize as baseline


ANGLES = (-10, -5, -2, -1, 0, 1, 2, 5, 10)
ZERO = ANGLES.index(0)
NAMES = ('forward', 'right')
TABLE = ROOT/'projection_course.csv'
GROUPS = ROOT/'projection_course_groups.csv'
FIELDS = ('pairs', 'control', *NAMES, 'windows')
GROUP_FIELDS = ('degrees', 'scheduled', 'matched', 'quiet', *NAMES)


def require(ok):
    if not ok:
        raise ValueError('inconsistent course comparison')


def states(original, mask, warns):
    """Keep changes in membership distinct from changes in the warning."""
    n, m = original.bit_count(), mask.bit_count()
    if original == mask:
        return '-' if n < 2 else 'W' if warns else 'Q'
    if n < 2:
        return 'U' if m >= 2 else 'X'
    return 'L' if m < 2 else 'M'


def common(control, forward, right):
    return control != '-' and set(forward+right) <= set('QW')


def pooled(rows):
    parent = read(BASE)
    baseline(parent)
    expected, observed = Counter(), Counter()
    for r in parent:
        expected[int(r['original_pairs']), r['original']] += int(r['windows'])
    totals, seen = Counter(), set()
    per = {k: Counter() for k in ANGLES}
    for r in rows:
        require(set(r) == set(FIELDS))
        p, n = int(r['pairs']), int(r['windows'])
        c, f, b = r['control'], r['forward'], r['right']
        require(str(p) == str(r['pairs']) and str(n) == str(r['windows']) and n > 0)
        key = p, c, f, b
        require(key not in seen and 0 <= p <= 4 and len(f) == len(b) == len(ANGLES))
        seen.add(key)
        require(c in (('Q', 'W') if p >= 2 else ('-',)))
        require(set(f+b) <= set('QWLM' if p >= 2 else '-UX'))
        observed[p, c+f[ZERO]+b[ZERO]] += n
        totals['scheduled'] += n
        for i, angle in enumerate(ANGLES):
            for arm in NAMES:
                status = r[arm][i]
                if status in 'MLUX':
                    per[angle][arm+'_'+status] += n
        if not common(c, f, b):
            continue
        totals['matched'] += n
        if c == 'W':
            totals['control_warned'] += n
            continue
        totals['quiet'] += n
        for arm in NAMES:
            vector = r[arm]
            totals[arm+'_always'] += n*('Q' not in vector)
            totals[arm+'_ever'] += n*('W' in vector)
            for i, angle in enumerate(ANGLES):
                flags = vector[ZERO]+vector[i]
                per[angle][arm] += n*(vector[i] == 'W')
                per[angle][arm+'_retained'] += n*(flags == 'WW')
                per[angle][arm+'_lost'] += n*(flags == 'WQ')
                per[angle][arm+'_added'] += n*(flags == 'QW')
    require(observed == expected and totals['quiet'] > 0)
    require(totals['matched'] == totals['quiet']+totals['control_warned'])
    for angle, cell in per.items():
        for arm in NAMES:
            require(totals[arm+'_always'] <= cell[arm] <= totals[arm+'_ever'] <= totals['quiet'])
            require(cell[arm] == cell[arm+'_retained']+cell[arm+'_added'])
            require(per[0][arm] == cell[arm+'_retained']+cell[arm+'_lost'])
    return totals, per


def summarize(rows, groups):
    totals, per = pooled(rows)
    data = defaultdict(list)
    for row in groups:
        require(set(row) == set(GROUP_FIELDS))
        values = tuple(int(row[k]) for k in GROUP_FIELDS)
        require(all(str(v) == str(row[k]) for k, v in zip(GROUP_FIELDS, values, strict=True)))
        k, n, matched, quiet, f, b = values
        require(k in ANGLES and 0 < n < totals['scheduled'] and n % 288 == 0)
        require(0 <= f <= quiet <= matched <= n and 0 <= b <= quiet)
        data[k].append(values[1:])
    for angle in ANGLES:
        group, cell = data[angle], per[angle]
        require(len(group) == 9)
        require(sorted(x[:3] for x in group) == sorted(x[:3] for x in data[0]))
        for name, col in zip(GROUP_FIELDS[1:], zip(*group, strict=True), strict=True):
            require(sum(col) == (cell[name] if name in NAMES else totals[name]))
        delta = cell['right']-cell['forward']
        gaps = [(n, r-f) for n, _, _, f, r in group]
        leave = [Fraction(100*(delta-g), totals['scheduled']-n) for n, g in gaps]
        cell.update(scheduled_pp=Fraction(100*delta, totals['scheduled']),
                    quiet_pp=Fraction(100*delta, totals['quiet']),
                    equal_pp=sum(Fraction(100*g, n) for n, g in gaps)/len(gaps),
                    positive=sum(g > 0 for _, g in gaps), tied=sum(g == 0 for _, g in gaps),
                    negative=sum(g < 0 for _, g in gaps), omit_min=min(leave), omit_max=max(leave))
    return totals, per


def rotation(angle):
    a = radians(angle)
    return ((cos(a), sin(a)), (-sin(a), cos(a)))


def nested(rows):
    """Test both outer angles and every sampled interior angle on the original gain set."""
    totals, per = pooled(rows)
    require(ANGLES == tuple(-a for a in reversed(ANGLES)))
    result = {}
    for arm in NAMES:
        cells = {}
        previous = per[0][arm]
        for offset, angle in enumerate(ANGLES[ZERO+1:], 1):
            c = Counter()
            for row in rows:
                if row['control'] != 'Q' or not common(row['control'], row['forward'], row['right']):
                    continue
                v = row[arm][ZERO-offset:ZERO+offset+1]
                n = int(row['windows'])
                c['any'] += n*('W' in v)
                c['interior_only'] += n*('W' in v and v[0] == v[-1] == 'Q')
                if v[offset] != 'W':
                    continue
                c['endpoints_'+v[0]+v[-1]] += n
                c['throughout'] += n*('Q' not in v)
                c['negative_return'] += n*(v[0] == 'W' and 'Q' in v[:offset])
                c['positive_return'] += n*(v[-1] == 'W' and 'Q' in v[offset+1:])
                c['endpoint_excess'] += n*(v[0] == v[-1] == 'W' and 'Q' in v)
            require(sum(c['endpoints_'+k] for k in ('QQ', 'QW', 'WQ', 'WW')) == per[0][arm])
            require(c['endpoints_WW']+c['endpoints_WQ'] == per[-angle][arm+'_retained'])
            require(c['endpoints_WW']+c['endpoints_QW'] == per[angle][arm+'_retained'])
            require(c['endpoints_WW'] == c['throughout']+c['endpoint_excess'])
            require(c['throughout'] <= previous and c['any'] >= per[0][arm])
            c['first_loss'] = previous-c['throughout']
            previous = c['throughout']
            cells[angle] = c
        require(previous == totals[arm+'_always'] and c['any'] == totals[arm+'_ever'])
        result[arm] = cells
    return result


def projections(lens, reports, anchors):
    """Compare the original lens calculation with direct perspective division at every angle."""
    import numpy as np
    from .report_projection import CUT, evaluate

    control, ahead, right = reports
    basis = np.stack((ahead-control, right-control))
    np.testing.assert_allclose(np.linalg.norm(basis, axis=-1), 25, rtol=0, atol=1e-8)
    np.testing.assert_allclose(basis[1], basis[0][..., [1, 0, 2]]*[1, -1, 0], rtol=0, atol=1e-8)
    psi = np.arctan2(basis[0, ..., 0], basis[0, ..., 1])
    scenes, manual = [control], [control]
    for angle in ANGLES:
        for j, (a, b) in enumerate(rotation(angle)):
            shifted = reports[1+j] if angle == 0 else control+a*basis[0]+b*basis[1]
            scenes.append(shifted)
            check = control.copy()
            direction = psi+radians(angle+90*j)
            check[..., 0] += 25*np.sin(direction)
            check[..., 1] += 25*np.cos(direction)
            manual.append(check)
    np.testing.assert_allclose(scenes, manual, rtol=0, atol=1e-8)
    present = np.isfinite(anchors[..., 0])
    delta, masks, _, inside = evaluate(lens, np.array(scenes), anchors, ~present)
    # Work directly in right/down/depth coordinates for the second calculation.
    xyz = np.asarray(manual)-lens.eye
    depth = np.sum(xyz*lens.R[0], axis=-1)
    require((depth > 0).all() and lens.h == lens.active)
    x = np.sum(xyz*lens.R[1], axis=-1)*lens.f/depth
    y = -np.sum(xyz*lens.R[2], axis=-1)*lens.f/depth
    u, v = x+lens.center[0], y+lens.center[1]
    valid = ((u >= -.5) & (v >= -.5) & (u < lens.w-.5) & (v < lens.h-.5)
             & (x*x+y*y <= lens.radius**2))
    np.testing.assert_array_equal(valid, inside)
    active = (valid & present).reshape(len(scenes), 288, 4)
    bits = sum(active[..., j].astype(int) << j for j in range(4))
    np.testing.assert_array_equal(bits, masks.reshape(len(scenes), 288))
    sums = []
    for j, z in enumerate((u, v)):
        e = (z-anchors[..., j]).reshape(len(scenes), 288, 4)
        sums.append(np.where(active, e, 0).sum(axis=-1))
    n = active.sum(axis=-1)
    warn = (n >= 2) & (np.hypot(*sums)*1000 >= CUT*lens.f*n)
    np.testing.assert_array_equal(warn, np.linalg.norm(delta, axis=-1).reshape(len(scenes), 288) >= CUT)
    return delta, bits.tolist(), warn.tolist()


def reconstruct(root):
    import numpy as np
    from optics import lens_from_record
    from .report_projection import CASES
    from .report_projection_study import packets

    def check_stop():
        if any((path/'STOP').exists() for path in (root, root.parent, root/'panel536', root/'clock12')):
            raise RuntimeError('stopped')

    def db(name):
        path = (root/(name+'-v1.sqlite')).resolve(strict=True)
        return closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True))

    check_stop()
    counts, by = Counter(), defaultdict(Counter)
    with db('report-projection') as projection, db('pixel-clock') as clock:
        views = list(projection.execute("SELECT id,passage,camera FROM views WHERE profile='guarded'"))
        require(len(views) == 55 and len({p for _, p, _ in views}) == 9)
        for i, passage, camera in views:
            check_stop()
            lens = lens_from_record(json.loads(camera), 0, True)
            _, kept, scenarios = packets(clock, passage, 'shared')
            reports = scenarios[[CASES.index(arm) for arm in ARMS]]
            xy = {k: (x, y) for k, x, y in projection.execute(
                'SELECT slot,ax,ay FROM observations WHERE id=?', (i,))}
            data, = projection.execute("SELECT slots FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
            anchors = np.full((96, 12, 2), np.nan)
            for k, observed in enumerate(unpack(data, 1152, 'h')):
                if observed >= 0:
                    d, j = divmod(k, 12)
                    require(kept[d, j])
                    anchors[d, j] = xy[observed]
            delta, bits, warn = projections(lens, reports, anchors)
            for a, (axis, m) in zip((0, 1+2*ZERO, 2+2*ZERO), ARMS, strict=True):
                values, masks = projection.execute("""SELECT delta,pairs FROM trials WHERE id=?
                    AND clock='shared' AND axis=? AND shift=?""", (i, axis, m)).fetchone()
                np.testing.assert_array_equal(delta[a].ravel(), unpack(values, 576, 'd'))
                np.testing.assert_array_equal(bits[a], unpack(masks, 288, 'B'))
            for w, mask in enumerate(bits[0]):
                c = states(mask, mask, warn[0][w])
                f, b = (''.join(states(mask, bits[j][w], warn[j][w]) for j in range(start, len(bits), 2))
                        for start in (1, 2))
                counts[mask.bit_count(), c, f, b] += 1
                group = by[passage]
                group['scheduled'] += 1
                if common(c, f, b):
                    group['matched'] += 1
                    if c == 'Q':
                        group['quiet'] += 1
                        for j, angle in enumerate(ANGLES):
                            group[angle, 'forward'] += f[j] == 'W'
                            group[angle, 'right'] += b[j] == 'W'
    rows = [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(counts.items())]
    cells = sorted((k, g['scheduled'], g['matched'], g['quiet'], g[k, 'forward'], g[k, 'right'])
                   for g in by.values() for k in ANGLES)
    return rows, [dict(zip(GROUP_FIELDS, x, strict=True)) for x in cells]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path)
    parser.add_argument('--write', type=Path, help='New aggregate directory, used only with private archives')
    args = parser.parse_args()
    require(not args.write or args.archives)
    paths = (TABLE, GROUPS)
    if args.archives:
        results = reconstruct(args.archives)
        summarize(*results)
        if args.write:
            args.write.mkdir(exist_ok=False)
            paths = tuple(args.write/p.name for p in paths)
            for path, rows in zip(paths, results, strict=True):
                with path.open('x', encoding='utf-8', newline='') as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
                    writer.writeheader()
                    writer.writerows(rows)
        for path, rows in zip(paths, results, strict=True):
            require(read(path) == [{k: str(v) for k, v in row.items()} for row in rows])
    totals, per = summarize(*map(read, paths))
    print(dict(totals))
    for k, cell in per.items():
        print(k, {name: round(float(v), 4) if isinstance(v, Fraction) else v for name, v in cell.items()})
    for arm, nested_cells in nested(read(paths[0])).items():
        for k, cell in nested_cells.items():
            print(arm, 'through', k, dict(cell))


if __name__ == '__main__':
    main()
