"""Reproduce the two offline projections from one fixed camera and one report per slot."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from .rooftop_manifest import fields, integer, label, number, require


METRICS = ('missing_position', 'missing_course', 'control_outside', 'forward_outside')
TOL = Fraction(1, 100_000_000)


def vector(values, size):
    require(type(values) is list and len(values) == size)
    return tuple(Fraction(str(number(x))) for x in values)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b, strict=True))


def cross(a, b):
    return a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]


def horizontal_normal(view, anchor):
    """Unnormalized bearing normal. Invert the supplied axes even if slightly rounded."""
    a, b, c = view.axes
    image = (anchor[0]-view.principal[0], anchor[1]-view.principal[1], view.focal)
    # Columns of the adjugate. The common determinant cancels in the projector.
    columns = cross(b, c), cross(c, a), cross(a, b)
    east, north = (dot(image, (col[j] for col in columns)) for j in (0, 1))
    return north, -east


@dataclass(frozen=True)
class Camera:
    center: tuple
    axes: tuple
    principal: tuple
    size: tuple
    focal: Fraction

    def inside(self, point):
        return all(-1 <= 2*x < 2*n-1 for x, n in zip(point, self.size, strict=True))

    def project(self, enu):
        delta = tuple(x-c for x, c in zip(enu, self.center, strict=True))
        x, y, depth = (dot(axis, delta) for axis in self.axes)
        if depth <= 0:
            return None
        uv = (self.principal[0]+self.focal*x/depth, self.principal[1]+self.focal*y/depth)
        return uv if self.inside(uv) else None


def camera(item, geometry):
    if geometry is None:
        require(item is None)
        return None
    fields(item, 'center_enu_m axes_enu principal_px width height')
    center = vector(item['center_enu_m'], 3)
    principal = vector(item['principal_px'], 2)
    size = integer(item['width']), integer(item['height'])
    focal = Fraction(str(number(geometry['focal_px'])))
    require(min(size) > 0 and focal > 0)
    rows = item['axes_enu']
    require(type(rows) is list and len(rows) == 3)
    axes = tuple(vector(row, 3) for row in rows)
    for i, a in enumerate(axes):
        for j, b in enumerate(axes):
            require(abs(dot(a, b)-int(i == j)) <= TOL)
    a, b, forward = axes
    require(dot(cross(a, b), forward) > 0)
    return Camera(center, axes, principal, size, focal)


def displacement(course, arm):
    require(arm in ('forward', 'right') and abs(dot(course, course)-1) <= TOL)
    e, n = course
    return (25*e, 25*n) if arm == 'forward' else (25*n, -25*e)


def project_pair(item, view, counts, *, include_right=False):
    fields(item, 'key enu_m course_en')
    result = dict(key=label(item['key']), control=None, forward=None)
    if include_right:
        result['right'] = None
    if item['enu_m'] is None:
        require(item['course_en'] is None)
        counts['missing_position'] += 1
        return result
    p = vector(item['enu_m'], 3)
    result['control'] = view.project(p)
    counts['control_outside'] += result['control'] is None
    if item['course_en'] is None:
        counts['missing_course'] += 1
        return result
    course = vector(item['course_en'], 2)
    for arm in (('forward', 'right') if include_right else ('forward',)):
        e, n = displacement(course, arm)
        result[arm] = view.project((p[0]+e, p[1]+n, p[2]))
        counts[arm+'_outside'] += result[arm] is None
    return result


def derive(row, view, counts, *, include_right=False):
    """Keep the original slot, including when a shift crosses the image boundary."""
    data = row['positions']
    require(type(data) is list and len(data) == 12 and type(row['anchors_px']) is list)
    if view is None:
        require(all(item is None for item in data))
    else:
        for xy in row['anchors_px']:
            require(view.inside(vector(xy, 2)))
    return [None if item is None else project_pair(item, view, counts, include_right=include_right)
            for item in data]


def support(rows, scores, eligible):
    counts = Counter(dict.fromkeys(METRICS, 0))
    for _, _, row in rows:
        counts.update({key: row[key] for key in METRICS})
    located = eligible-counts['missing_position']
    require(located == scores['control_pairs']+counts['control_outside'])
    require(located == scores['forward_pairs']+counts['forward_outside']+counts['missing_course'])
    return dict(counts)
