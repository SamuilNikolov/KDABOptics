"""Interpolate the current optical candidates to a report timestamp without report positions."""
from math import hypot,isfinite

LIMIT = .065


def normalize(v):
    if len(v)!=3 or not all(map(isfinite,v)) or abs(hypot(*v)-1.)>.001:
        raise ValueError('expected a unit direction')
    d = hypot(*v)
    return tuple(x/d for x in v)


def line(points,t):
    """Least-squares direction evaluated inside the most recent time interval."""
    n = len(points)
    center = sum(s-t for s,_ in points)/n
    delta = [s-t-center for s,_ in points]
    var = sum(x*x for x in delta)
    w = [1/n-center*x/var for x in delta]
    vector = tuple(sum(a*v[j] for a,(_,v) in zip(w,points)) for j in range(3))
    length = hypot(*vector)
    if length<.99:
        raise ValueError('incompatible directions within track')
    return tuple(x/length for x in vector)


def predict(history,t):
    """Predict for all candidates on the first frame at or past t. Never search by identity."""
    frames = history[-5:]
    if not frames or not isfinite(t):
        raise ValueError('expected optical history and finite time')
    times = [f['t'] for f in frames]
    if (not all(map(isfinite,times)) or any(b<=a for a,b in zip(times,times[1:]))
            or t>times[-1] or (len(times)>1 and t<=times[-2])):
        raise ValueError('expected the first exposure at or after the report')
    if times[-1]-t>LIMIT:
        return []
    tracks = []
    for f in frames:
        lookup = {o['track']:o for o in f['observations']}
        if len(lookup)!=len(f['observations']):
            raise ValueError('duplicate track')
        tracks.append(lookup)
    output = []
    for key,current in tracks[-1].items():
        history = []
        for when,lookup in reversed(list(zip(times,tracks))):
            if history and (history[-1][0]-when>LIMIT or times[-1]-when>.18):
                break
            if key not in lookup or lookup[key]['eye_enu']!=current['eye_enu']:
                break
            history.append((when,normalize(lookup[key]['ray_enu'])))
        raw = history[0][1]
        pair = line(history[:2],t) if len(history)>=2 else raw
        five = line(history,t) if len(history)==5 else pair
        output.append(dict(track=key,samples=len(history),current=raw,pair=pair,five=five))
    return output
