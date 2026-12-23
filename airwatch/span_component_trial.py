"""Evaluate signed up and horizontal depth once per recording, with truth downstream."""
import numpy as np

from .elevation_trial import camera, perturbation
from .rate_capture import Capture
from .reserve_protocol import identifier
from .span_component_stream import Monitor

# Each dose is (up, horizontal along optical azimuth, delay). Reverse both
# spatial signs on alternate noise draws, preserving the relative direction.
CASES = dict(noisy=(0,0,0),up10=(10,0,0),down10=(-10,0,0),up25=(25,0,0),
             delay=(0,0,1),up_delay=(10,0,1),ground150=(0,150,0),ground500=(0,500,0),
             up_ground150=(10,150,0),up_reverse150=(-10,150,0),up_ground500=(10,500,0))
CONTROLS = dict(up=dict(up10='noisy',down10='noisy',up25='noisy',up_delay='delay',
                        up_ground150='ground150',up_reverse150='ground150',
                        up_ground500='ground500'),
                depth=dict(ground150='noisy',ground500='noisy',up_ground150='up10',
                           up_reverse150='down10',up_ground500='up10'))


def feed_for(state,case,sign):
    h,g,delay = CASES[case]
    delta = np.zeros_like(state[4])
    if g:
        delta = perturbation(state[4], 'ground'+str(g), sign)
    delta[:,2] = h*sign
    delta[state[0]<camera.ONSET] = 0.
    modified = list(state)
    modified[6] = state[6]+delta
    return camera.reports(modified,'delay' if delay else 'noisy',sign)


def endpoint(frames,feed):
    """Stop after the first decision on the fixed report index, with no retries."""
    stamps = feed.stamps['A']
    points = feed.points['A']
    engine = Capture(5,'A',(2.,))
    monitor = Monitor()
    pending = {}
    used = {}
    sent = done = 0
    for frame in frames:
        packets = []
        t = frame['t']
        while sent<len(stamps) and stamps[sent]<=t:
            packets.append((sent,stamps[sent],points[sent]))
            sent += 1
        for i,_,fit in engine.step(frame,feed.snapshot(t),packets):
            pending[i] = fit
        while done in pending:
            stamp = stamps[done]
            fit = pending.pop(done)
            used[stamp] = fit
            row = monitor.push(stamp,points[done],fit)
            if done==camera.INDEX:
                if row['status']=='ready':
                    row.update(monitor.solve(), decision_s=t, stamps=[x[0] for x in monitor.window.samples])
                return row, used
            done += 1
    return dict(status='unfinished'),used


def audit(clip, stamps, used, sky, fleet):
    """Check all fitted bearings, and the extra history that could enter the width fit."""
    links = set(camera.verify_tracks(clip,{t:used[t] for t in stamps}).values())
    bearing = 'wrong' if 'wrong' in links else 'unknown' if 'unknown' in links else 'verified'
    if sky['status']!='estimated':
        return bearing, 'unavailable', None
    samples = [used[t] for t in sky['stamps_s']]
    first = min(r['exposure_s'] for r in samples)-2.5
    last = max(r['exposure_s'] for r in samples)
    track = samples[0]['track']
    refs = [v for f,labels in zip(clip['optical'],clip['targets'],strict=True)
            if first<=f['t']<=last for o,v in zip(f['observations'],labels,strict=True)
            if o['track']==track]
    if not refs:
        raise ValueError('missing optical reference history')
    wrong = bearing=='wrong' or any(v and v!=clip['actor'] for v in refs)
    unknown = bearing=='unknown' or not all(refs)
    link = 'wrong' if wrong else 'unknown' if unknown else 'verified'
    if link!='verified':
        return bearing, link, None
    def location(times):
        return fleet.at(np.asarray(times))[clip['actor']][:,:3]-clip['eye']
    slant = np.linalg.norm(location([r['exposure_s'] for r in samples]),axis=1)
    distance = np.asarray([r['span_m'] for r in samples])
    actual = location(sky['stamps_s'])
    ray = np.asarray([r['ray_enu'] for r in samples])
    sight = actual/np.linalg.norm(actual,axis=1)[:,None]
    angle = np.degrees(2*np.arcsin(np.minimum(1.,np.linalg.norm(ray-sight,axis=1)/2)))
    up = (distance*ray[:,2]-actual[:,2]).mean()
    return bearing, link, dict(max_fraction=float(np.max(np.abs(slant/distance-1))),
                              max_deg=float(angle.max()), mean_range_bias_m=float((distance-slant).mean()),
                              visual_up_bias_m=float(up))


def block(fleet,clip,spec,source):
    seed = spec['seed']
    tag = ([spec['clip'],seed,5,'cadence836'] if source=='cadence'
           else ['pose843',clip['actor'],clip['phase'],seed])
    state = camera.signals(fleet,clip,5,int(identifier(tag)[:12],16))
    start = clip['optical'][0]['t']
    for case in CASES:
        feed = feed_for(state,case,(-1)**seed)
        row,used = endpoint(clip['optical'],feed)
        result = dict(case=case,status=row['status'],bearing_link='unavailable',
                      link='unavailable',decision_s=None,audit=None,
                      bearing=dict(status='unavailable'),span=dict(status='unavailable'))
        if row['status']=='ready':
            if row['from_s']<start+camera.ONSET or len(row['stamps'])!=31:
                raise ValueError('unexpected endpoint support')
            sky = row['span']
            b,link,quality = audit(clip,row['stamps'],used,sky,fleet)
            result.update(bearing_link=b,link=link,decision_s=row['decision_s']-start,
                          audit=quality,bearing=row['bearing_height'],span=sky)
        yield result
