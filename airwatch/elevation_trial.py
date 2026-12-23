"""Matched elevation experiments using analytical or recorded synthetic optical tracks."""
from itertools import product

import numpy as np

from . import height_recorded as camera, height_trial as analytic
from .clock_stream import Window
from .elevation import estimate
from .elevation_stream import solve
from .reserve_protocol import identifier

EXTRA = ('ground150', 'ground500', 'up_ground150', 'up_reverse150')
SOURCES = ('analytical', 'recorded')
CONTROLS = {
    'analytical': dict(up10='quiet', up_clock='clock', up_east_drift='east_drift',
                       up_lateral_drift='drift2'),
    'recorded': dict(camera.CONTROLS),
}
for _controls in CONTROLS.values():
    _controls.update(up_ground150='ground150', up_reverse150='ground150')


def settings(source):
    if source == 'analytical':
        return list(analytic.CASES+EXTRA), list(analytic.SIGMAS), list(analytic.DURATIONS)
    if source == 'recorded':
        return list(camera.CASES+EXTRA), [3.], list(camera.DURATIONS)
    raise ValueError('unknown source')


def perturbation(ray, case, sign):
    """Move the reported ground coordinates along azimuth without changing altitude."""
    if case not in EXTRA or sign not in (-1, 1):
        raise ValueError('unsupported shift')
    delta = np.zeros_like(ray, dtype=float)
    size = 500. if case == 'ground500' else 150.
    delta[:, :2] = sign*size*ray[:, :2]/np.linalg.norm(ray[:, :2], axis=1)[:, None]
    if case.startswith('up'):
        delta[:, 2] = sign*(-10. if case == 'up_reverse150' else 10.)
    return delta


def analytical(fleet, spec):
    track = fleet.tracks[spec['actor']]
    station = analytic.onset(fleet, spec['actor'], spec['phase'], spec['seed'], 'development')
    rays, rates, noise = analytic.measurements(track, station, spec)
    sign = (-1)**spec['seed']
    cases = list(analytic.scenarios(track, station, sign))
    base = next(p for c,p,_ in cases if c == 'quiet')
    for c in EXTRA:
        shift = perturbation(base, c, sign)
        cases.append((c, base+shift, float(shift[0, 2])))
    for c, points, target in cases:
        for sigma, duration in product(analytic.SIGMAS, analytic.DURATIONS):
            use = abs(analytic.TIMES) <= duration/2
            result = estimate(analytic.TIMES[use], rays[use], rates[use],
                              (points+sigma*noise)[use], sigma=sigma)
            yield dict(case=c, sigma=sigma, duration=duration, expected_m=target,
                       link='assumed', decision_s=None, fit=result)


def endpoint(estimates, feed, duration):
    window = Window(camera.HZ, duration)
    for i in range(camera.INDEX+1):
        end = window.push(feed.stamps['A'][i], feed.points['A'][i], estimates[i, 2.])
    return end, solve(window) if end['status']=='ready' else dict(status='unavailable')


def recorded(fleet, clip, spec):
    name, seed = spec['clip'], spec['seed']
    key = int(identifier([name, seed, camera.HZ, 'cadence836'])[:12], 16)
    state = camera.signals(fleet, clip, camera.HZ, key)
    start = clip['optical'][0]['t']
    sign = (-1)**seed
    for c in camera.CASES+EXTRA:
        if c in EXTRA:
            modified = list(state)
            shift = perturbation(state[4], c, sign)
            shift[state[0]<camera.ONSET] = 0.
            modified[6] = state[6]+shift
            feed = camera.reports(modified, 'noisy', sign)
        else:
            feed = camera.reports(state, c, sign)
        estimates = camera.capture(clip['optical'], feed, camera.HZ)
        fitted = {d:endpoint(estimates, feed, d) for d in camera.DURATIONS}
        labels = camera.verify_tracks(clip, estimates)
        up = sign*(25. if c=='up25' else 10.) if c in CONTROLS['recorded'] else 0.
        if c == 'up_reverse150':
            up = -up
        for d, (end, result) in fitted.items():
            ready = end['status']=='ready'
            link = camera.attribution(labels, end['samples']) if ready else 'unavailable'
            if ready and end['from_s'] < start+camera.ONSET:
                raise ValueError('incomplete history')
            decision = estimates[camera.INDEX, 2.]['available_s']-start if ready else None
            yield dict(case=c, duration=d, sigma=3., link=link, decision_s=decision,
                       expected_m=None if c=='radial150' else up, fit=result)
