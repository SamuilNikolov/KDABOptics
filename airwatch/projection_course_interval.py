"""Enclose fixed camera projections for continuous common rotations of horizontal offsets."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import json
from math import ceil, factorial, floor, gcd
from pathlib import Path
import sqlite3

from . import projection_course as course
from .projection_pick import ROOT, read, unpack


TABLE = ROOT/'projection_course_interval.csv'
FIELDS = ('arm', 'sampled', 'continuous', 'windows')
SPANS = (1, 2, 5, 10)
SCALE = 1 << 150
GRID = 10**14


def require(ok):
    if not ok:
        raise ValueError('inconsistent interval calculation')


def exact(value):
    """Integer in units of 2^-150. Reject any input that would require rounding."""
    n, d = value.as_integer_ratio()
    require(SCALE % d == 0)
    return n*(SCALE//d)


def atan_bounds(d):
    upper = sum(Fraction((-1)**k, (2*k+1)*d**(2*k+1)) for k in range(17))
    return upper-Fraction(1, 35*d**35), upper


@lru_cache(None)
def endpoints(degrees):
    """Enclose tan(alpha/2) using Machin's identity and alternating series bounds."""
    require(type(degrees) is int and 0 <= degrees <= 10)
    lo, hi = atan_bounds(5)
    l, h = atan_bounds(239)
    a = (16*lo-4*h)*degrees/360
    b = (16*hi-4*l)*degrees/360
    require(0 <= a <= b < Fraction(1, 10))
    def series(x, start, n):
        return sum((-1)**j*x**(start+2*j)/factorial(start+2*j) for j in range(n))
    lower = GRID*series(a, 1, 6)/series(a, 0, 7)
    upper = GRID*series(b, 1, 7)/series(b, 0, 6)
    return floor(lower), ceil(upper)


@dataclass(frozen=True)
class Sensor:
    width: int
    height: int
    cx: int
    cy: int
    focal: int

    def inside(self, u, v, z):
        if z <= 0:
            return False
        scale = SCALE*z
        return (-scale <= 2*u < (2*self.width-1)*scale and -scale <= 2*v < (2*self.height-1)*scale
                and 4*((u-self.cx*z)**2+(v-self.cy*z)**2) <= (self.width**2+self.height**2)*scale**2)


def calibration(meta):
    cam = meta['cameras']['cam0']
    require(cam['projection'] == cam['fit'] == 1 and cam['f_px'] > 0)
    width, height = meta['edge'], cam['height']
    require(type(width) is int and type(height) is int and width >= height > 0)
    sensor = Sensor(width, height, exact(cam['cx']), exact(cam['cy'])-(width-height)*SCALE//2,
                    exact(cam['f_px']))
    rows = [tuple(map(exact, cam[k])) for k in ('right', 'up', 'forward')]
    rows[1] = tuple(-x for x in rows[1])
    return sensor, tuple(map(exact, cam['enu'])), rows


def ray(model, enu, direction, anchor, arm):
    """Homogeneous quadratics for one projected report, in the archived local frame."""
    sensor, eye, axes = model
    e, n = map(exact, direction)
    if arm == 'right':
        e, n = n, -e
    elif arm == 'control':
        e, n = 0, 0
    else:
        require(arm == 'forward')
    delta = tuple(exact(v)-c for v, c in zip(enu, eye, strict=True))
    columns = []
    for axis in axes:
        base = sum(x*y for x, y in zip(axis, delta, strict=True))
        along = 25*(axis[0]*e+axis[1]*n)
        across = 25*(axis[0]*n-axis[1]*e)
        # Coefficients already absorb the grid scale and half the linear term.
        columns.append(((base+along)*GRID**2, across*GRID, base-along))
    factor = gcd(*(x for col in columns for x in col))
    require(factor > 0)
    x, y, z = [tuple(v//factor for v in col) for col in columns]
    u = tuple(sensor.focal*a+sensor.cx*b for a, b in zip(x, z))
    v = tuple(sensor.focal*a+sensor.cy*b for a, b in zip(y, z))
    return (u, v, z), tuple(map(exact, anchor))


def vertex(coeffs, a, b):
    return tuple(c0+c1*(a+b)+c2*a*b for c0, c1, c2 in coeffs)


def enclose(sensor, rays, low, high, inner):
    """A bound on the norm of the mean residual. Only endpoints can witness a lost report."""
    require(2 <= len(rays) <= 4 and low <= high)
    x_min = y_min = x_max = y_max = 0
    for coeffs, (ax, ay) in rays:
        points = [vertex(coeffs, low, low)]
        if low != high:
            points.extend((vertex(coeffs, low, high), vertex(coeffs, high, high)))
        for i, point in enumerate(points):
            if not sensor.inside(*point):
                if (i == 0 and abs(low) <= inner) or (i == 2 and abs(high) <= inner):
                    return 'outside'
                return 'check_visibility'
        # Divide outward to integer pixel bounds in units of 2^-150.
        x_min += min(u//z for u, _, z in points)-ax
        x_max += max(-(-u//z) for u, _, z in points)-ax
        y_min += min(v//z for _, v, z in points)-ay
        y_max += max(-(-v//z) for _, v, z in points)-ay
    limit = (5*len(rays)*sensor.focal)**2
    lower = max(0, x_min, -x_max)**2 + max(0, y_min, -y_max)**2
    upper = max(x_min**2, x_max**2) + max(y_min**2, y_max**2)
    if lower*1_000_000 >= limit:
        return 'W'
    if upper*1_000_000 < limit:
        return 'Q'
    return 'split'


def interval(sensor, rays, degrees, *, max_depth=24, budget=4096):
    """A quiet example suffices for failure, but all intervals must still establish support."""
    inner, outer = endpoints(degrees)
    stack = [(-outer, outer, 0)]
    quiet = ambiguous = visibility = False
    used = 0
    while stack:
        if used >= budget:
            return '?'
        low, high, depth = stack.pop()
        state = enclose(sensor, rays, low, high, inner)
        used += 1
        if state == 'outside':
            return 'O'
        if state == 'W':
            continue
        if state == 'Q' and low <= inner and high >= -inner:
            quiet = True
        if quiet and state != 'check_visibility':
            continue
        if depth >= max_depth or high-low <= 1:
            visibility |= state == 'check_visibility'
            ambiguous = True
            continue
        mid = (low+high)//2
        stack.extend(((low, mid, depth+1), (mid, high, depth+1)))
    if visibility:
        return '?'
    if quiet:
        return 'Q'
    return '?' if ambiguous else 'W'


def grid(sensor, rays):
    """Bound each specified angle including the small endpoint rounding interval."""
    flags = ''
    for angle in course.ANGLES:
        lo, hi = endpoints(abs(angle))
        a, b = (-hi, -lo) if angle < 0 else (lo, hi)
        flag = enclose(sensor, rays, a, b, lo)
        require(flag in ('W', 'Q'))
        flags += flag
    return flags


def summarize(rows):
    source = read(course.TABLE)
    expected, actual = Counter(), Counter()
    for row in source:
        for arm in course.NAMES:
            if row['control'] == 'Q' and row[arm][course.ZERO] == 'W':
                expected[arm, row[arm]] += int(row['windows'])
    result = {arm: {k: Counter() for k in SPANS} for arm in course.NAMES}
    seen = set()
    for row in rows:
        require(set(row) == set(FIELDS))
        arm, flags, status = key = tuple(row[k] for k in FIELDS[:-1])
        n = int(row['windows'])
        require(key not in seen and (arm, flags) in expected and 0 < n <= expected[arm, flags])
        require(str(n) == str(row['windows']) and len(status) == 4 and set(status) <= set('WQO?'))
        seen.add(key)
        actual[arm, flags] += n
        for j, (k, s) in enumerate(zip(SPANS, status, strict=True), 1):
            survived = 'Q' not in flags[course.ZERO-j:course.ZERO+j+1]
            require(s != 'W' or (survived and not set(status[:j-1]) & set('QO')))
            require(s not in 'WQ' or 'O' not in status[:j-1])
            counts = result[arm][k]
            counts[s] += n
            counts['nominal'] += n
            counts['sampled'] += n*survived
            counts['interior_quiet'] += n*(survived and s == 'Q')
            counts['sampled_unresolved'] += n*(survived and s == '?')
            counts['sampled_outside'] += n*(survived and s == 'O')
    require(actual == expected)
    nested = course.nested(source)
    for arm, spans in result.items():
        for k, c in spans.items():
            require(c['nominal'] == sum(c[label] for label in 'WQO?'))
            require(c['sampled'] == nested[arm][k]['throughout'] == c['W']+c['interior_quiet']
                    + c['sampled_unresolved']+c['sampled_outside'])
    return result


def reconstruct(root):
    def stop():
        if any((path/'STOP').exists() for path in (root, root.parent, root/'panel536', root/'clock12')):
            raise RuntimeError('stopped')

    def db(name):
        path = (root/(name+'-v1.sqlite')).resolve(strict=True)
        return closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True))

    stop()
    patterns, checks = Counter(), Counter()
    with db('report-projection') as projection, db('pixel-clock') as clock:
        views = list(projection.execute("SELECT id,passage,camera FROM views WHERE profile='guarded'"))
        require(len(views) == 55 and len({p for _, p, _ in views}) == 9)
        for i, passage, camera in views:
            stop()
            model = calibration(json.loads(camera))
            sensor = model[0]
            xyz, unit = clock.execute("""SELECT reported,unit FROM packets
                WHERE passage=? AND scenario='same'""", (passage,)).fetchone()
            positions, directions = unpack(xyz, 4608, 'd'), unpack(unit, 2304, 'd')
            xy = {k: (x, y) for k, x, y in projection.execute(
                'SELECT slot,ax,ay FROM observations WHERE id=?', (i,))}
            data, = projection.execute("SELECT slots FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
            slots = unpack(data, 1152, 'h')
            masks = []
            for axis, m in course.ARMS:
                bits, = projection.execute("""SELECT pairs FROM trials WHERE id=?
                    AND clock='shared' AND axis=? AND shift=?""", (i, axis, m)).fetchone()
                masks.append(unpack(bits, 288, 'B'))
            for w in range(288):
                idx = [j for j in range(4*w, 4*w+4) if slots[j] >= 0]
                mask = sum(1 << (j % 4) for j in idx)
                require(all(mask == bits[w] for bits in masks))
                if len(idx) < 2:
                    checks[len(idx), '-', '-'*9, '-'*9] += 1
                    continue
                def rays(arm):
                    return [ray(model, positions[4*j:4*j+3], directions[2*j:2*j+2], xy[slots[j]], arm)
                            for j in idx]
                control = enclose(sensor, rays('control'), 0, 0, 0)
                require(control in ('Q', 'W'))
                flags = []
                for arm in course.NAMES:
                    points = rays(arm)
                    sampled = grid(sensor, points)
                    flags.append(sampled)
                    if control == 'Q' and sampled[course.ZERO] == 'W':
                        # A proof on a larger span also proves persistence on every subset.
                        status = ''
                        for k in reversed(SPANS):
                            value = 'W' if status.startswith('W') else interval(sensor, points, k)
                            status = value + status
                        patterns[arm, sampled, status] += 1
                checks[len(idx), control, *flags] += 1
    require(checks == Counter({(int(r['pairs']), r['control'], r['forward'], r['right']): int(r['windows'])
                               for r in read(course.TABLE)}))
    return [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(patterns.items())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path)
    parser.add_argument('--write', type=Path)
    args = parser.parse_args()
    require(not args.write or args.archives)
    path = args.write or TABLE
    if args.archives:
        rows = reconstruct(args.archives)
        summarize(rows)
        if args.write:
            with path.open('x', encoding='utf-8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        require(read(path) == [{k: str(v) for k, v in r.items()} for r in rows])
    for arm, data in summarize(read(path)).items():
        for k, totals in data.items():
            print(arm, k, dict(totals))


if __name__ == '__main__':
    main()
