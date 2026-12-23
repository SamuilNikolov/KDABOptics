"""Fixed-packet elevation after transport loss. Labels enter only after all fits."""
from sitegeo import llh
from .arrival import ArrivalQueue
from .clock_stream import released
from .delivery_campaign import inputs
from .delivery_replay import arrivals
from .elevation_trial import camera, perturbation
from .elevation_stream import solve
from .intermittent_height import History, GAPS
from .reserve_protocol import identifier

PROFILES = (('prompt',250), ('bursty',250), ('slow',250), ('slow',800))
CASES = ('noisy','up10','drift2','up_drift','delay','up_delay','ground150','up_reverse150')


def endpoint(events, hold, stamp):
    """Share optical fits, never the gap decisions. No retry on a missing endpoint."""
    windows = [History(g) for g in GAPS]
    queue = ArrivalQueue(hold/1000.)
    estimates = {}
    epoch = None
    results = [dict(gaps=g, status='absent', samples=None, decision_s=None,
                    fit=dict(status='unavailable'), used=[]) for g in GAPS]
    for t, point, fit, when, simulated, current in released(events, queue, 'A', 5):
        if current != epoch or simulated:
            raise ValueError('expected one epoch and receiver ticks')
        if t > stamp:
            continue
        estimates[t] = fit
        for w, row in zip(windows, results, strict=True):
            end = w.push(t, point, fit, when)
            if t != stamp:
                continue
            row.update(status=end['status'], decision_s=when, samples=end.get('samples'))
            if end['status']=='ready':
                row.update(fit=solve(w), used=[a[0] for a in w.samples])
    return results, estimates, dict(queue.counts)


def decoded(state, case, sign):
    if case in ('ground150','up_reverse150'):
        modified = list(state)
        shift = perturbation(state[4], case, sign)
        shift[state[0]<camera.ONSET] = 0.
        modified[6] = state[6]+shift
        feed = camera.reports(modified, 'noisy', sign)
    else:
        feed = camera.reports(state, case, sign)
    return [dict(id='A',t=t,lon=float(x),lat=float(y),h=float(z))
            for t,(x,y,z) in zip(feed.stamps['A'],llh(feed.points['A']),strict=True)]


def score(clip, rows, estimates, start):
    selected = {t:estimates[t] for r in rows for t in r['used']}
    refs = camera.verify_tracks(clip, selected)
    for row in rows:
        used = row.pop('used')
        row['link'] = 'unavailable'
        if used:
            if min(used)<start+camera.ONSET:
                raise ValueError('pre-intervention packet')
            labels = {refs[t] for t in used}
            row['link'] = ('wrong' if 'wrong' in labels else
                           'unknown' if 'unknown' in labels else 'verified')
        if row['decision_s'] is not None:
            row['decision_s'] -= start
        yield row


def target(case, seed):
    scale = -10. if case=='up_reverse150' else 10. if case.startswith('up') else 0.
    return scale*(-1)**seed


def measure(fleet, clip, spec):
    frames, _ = inputs(clip)
    name, seed, profile, hold = (spec[k] for k in ('clip','seed','profile','hold_ms'))
    state = camera.signals(fleet, clip, 5, int(identifier([name,seed,5,'cadence836'])[:12],16))
    delay = int(identifier([name,seed,'delivery841'])[:12],16)
    for c in CASES:
        packets = decoded(state, c, (-1)**seed)
        events = arrivals(frames, packets, profile, delay)
        rows, estimates, counts = endpoint(events, hold, packets[camera.INDEX]['t'])
        if counts['frames_released'] != len(frames):
            raise ValueError('exposure audit requires full frame delivery')
        for row in score(clip, rows, estimates, frames[0]['t']):
            yield dict(row, case=c, sigma=3., duration=6., expected_m=target(c,seed),
                       released=counts.get('reports_released',0))
