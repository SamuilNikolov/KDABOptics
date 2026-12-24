"""Exact ambiguity examples for the common-clock experiment. No tape cache required."""
import json
from math import hypot

from .epoch_shift import optical
from .freshness import Camera,Fix,Monitor
from .gateway_async import asynchronous
from .gateway_bounds import Observation
from .gateway_fit import Sample,compare,terms_at
from .sparse_motion import dot,unit


def crossing(name,speed,lag,shift=0.,onset=6.):
    camera = Camera()
    tracker = Monitor(1)
    rows = []
    for i in range(361):
        t = i/30.
        position = (speed*(t-6.),900.,80.)
        ray = unit(position)
        camera.add(dict(t=t,observations=[dict(track=1,eye_enu=(0.,0.,0.),ray_enu=ray)]),t)
        if i%30:
            continue
        x = position[0]-speed*lag*(t>=6.)+shift*(t>=onset)
        f = Fix(t,t+.2,(x,*position[1:]),.6,(speed,0.,0.))
        result = tracker.push(f,camera,f.arrival)
        key = tracker.key if 'track' in result else None
        link = (key,tracker.start) if key else None
        rate = hypot(*f.speed)*max(0.,1.-dot(ray,unit(f.speed))**2)**.5
        sample = Sample(name,t,f.arrival,f,key is not None and tracker.anchors>=2)
        rows.append(Observation(sample,link,optical(camera,key,f),rate))
    return rows


def demo():
    peers = {str(v):[r.sample for r in crossing(str(v),v,.5)] for v in (20,35,65,78)}
    event = compare(terms_at('target',peers,10.),10.,require_links=2)
    if event is None or event.kind!='time':
        raise ValueError('missing peer timing evidence')
    tapes = {'clock_only':crossing('target',40.,.5),
             'shift_only':crossing('target',40.,0.,-20.),
             'cancellation':crossing('target',40.,.5,20.),
             'no_change':crossing('target',40.,0.),
             'two_seconds_earlier':crossing('target',40.,.5,50.,4.),
             'two_seconds_later':crossing('target',40.,.5,50.,8.)}
    if tapes['clock_only']!=tapes['shift_only'] or tapes['cancellation']!=tapes['no_change']:
        raise ValueError('the ambiguity control failed')
    for key,tape in tapes.items():
        interval = asynchronous(tape,event,12.)
        yield dict(case=key,peer_lag_s=round(event.lag_s,3),
                   range_m=[round(interval.low,2),round(interval.high,2)],
                   direction=interval.direction,image_agrees=interval.image_agrees)


if __name__=='__main__':
    for row in demo():
        print(json.dumps(row,allow_nan=False))
