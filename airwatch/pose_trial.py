"""Single-ID pose checks on independent optical tracks and simulated comparison reports."""
from bisect import bisect_left
from collections import defaultdict

import numpy as np

from sitegeo import llh
from .cadence_campaign import END,ONSET,signals
from .integrity import Feed,Integrity
from .pose_evidence import ANGLES,FIELDS,PoseHistory,RECENT,THRESHOLDS,residuals,wrap
from .reserve_protocol import identifier

HZ = 5
MAGNITUDES = dict(heading_deg=(5.,10.,20.),pitch_deg=(3.,6.,10.),roll_deg=(2.,5.,10.),
                  height_m=(5.,10.,25.),range_m=(50.,100.,150.))
METHODS = ('level','change')
ANGLE_NOISE_DEG = .25


def links(frames,feed,report_id='A'):
    """Pair at the first exposure. A motion estimate or metadata cannot choose the track."""
    monitor = Integrity(HZ)
    stamps = feed.stamps[report_id]
    i = epoch = 0
    active = None
    for frame_index,f in enumerate(frames):
        t,obs = f['t'],f['observations']
        reports = feed.snapshot(t)
        checks = monitor.step(t,obs,reports)
        match = None
        for o,r in zip(obs,checks,strict=True):
            if r['report_id']!=report_id:
                continue
            if r['status'] in ('report_gap','ambiguous'):
                active = None
            elif 'residual' in r:
                link = monitor.links[o['track']]
                if active is not link:
                    active = link
                    epoch += 1
                match = dict(epoch=epoch,frame=frame_index,track=o['track'],
                             sample=o,distance=r['residual']['reported_range_m'])
        while i<len(stamps) and stamps[i]<=t:
            ok = match and reports[report_id]['t']==stamps[i]
            yield t,match if ok else None
            i += 1
    for _ in stamps[i:]:
        yield None,None


def observe(stamps,matches,metadata,field):
    """Causal residual histories. No evaluator labels or change time are supplied."""
    history = PoseHistory(HZ)
    for i,(stamp,(t,match),report) in enumerate(zip(stamps,matches,metadata,strict=True)):
        if match is None:
            history.step(stamp,None,{})
            continue
        values = residuals(report,match['sample'],match['distance'])
        selected = {field:values[field]} if field in values else {}
        for (_,method),event in history.step(stamp,match['epoch'],selected).items():
            yield dict(event,method=method,available_s=t)


def verify(clip,matches):
    """Reference correspondence enters only after the optical track is selected."""
    frames = clip['optical']
    labels = [{o['track']:v for o,v in zip(f['observations'],a,strict=True)}
              for f,a in zip(frames,clip['targets'],strict=True)]
    return [bool(m and labels[m['frame']][m['track']]==clip['actor']) for t,m in matches]


def score(events,verified,first,at,end,expected,field):
    """Keep early, off-target, missing and unverified outcomes in the denominator."""
    rows = defaultdict(list)
    for e in events:
        if e['available_s']>=end:
            continue
        ok = all(verified[e['first']:e['last']+1])
        rows[e['method']].append(dict(e,verified=ok))
    for method in METHODS:
        before = [e for e in rows[method] if e['last']<first]
        after = [e for e in rows[method] if e['last']>=first]
        # Local changes estimate the injected jump only at this boundary.
        # A persistent level can also use subsequent all-post windows.
        complete = [e for e in after if e['last']>=first+RECENT-1 and e['verified']
                    and (method=='level' or e['last']==first+RECENT-1)]
        values = [e['value'] for e in complete]
        errors = [abs(wrap(v-expected) if field in ANGLES else v-expected) for v in values]
        for threshold in THRESHOLDS[field]:
            alert = next((e for e in after if abs(e['value'])>=threshold),None)
            response = alert['value'] if alert else None
            valid = bool(alert and alert['verified'] and
                         (method=='level' or alert['first']<first))
            diff = response-expected if valid else None
            if valid and field in ANGLES:
                diff = wrap(diff)
            yield dict(field=field,method=method,threshold=threshold,expected=expected,
                       votes=len(after),verified_votes=sum(e['verified'] for e in after),
                       verified_mask=sum(1<<(e['last']-first) for e in after if e['verified']),
                       alert_index=alert['last']-first if alert else None,
                       eligible=len(complete),estimate=float(np.median(values)) if values else None,
                       error=float(np.median(errors)) if errors else None,
                       early=any(abs(e['value'])>=threshold for e in before),
                       alert_s=alert['available_s']-at if alert else None,
                       verified=bool(alert and alert['verified']),
                       response=response,aligned=valid,
                       first_error=abs(diff) if valid else None)


def block(fleet,clip,seed):
    """The same report draw is used across optical arms and paint treatments."""
    actor = clip['actor']
    rng = int(identifier(['pose843',actor,clip['phase'],seed])[:12],16)
    elapsed,t,position,_,ray,_,noise,_ = signals(fleet,clip,HZ,rng)
    angle = fleet.at(t)[actor][:,3:6]
    angle += np.random.default_rng(rng+1).normal(0.,ANGLE_NOISE_DEG,angle.shape)
    first = bisect_left(elapsed,ONSET)
    at = clip['optical'][0]['t']
    def associate(delta):
        coords = llh(position+noise+delta)
        feed = Feed()
        for stamp,(lon,lat,h) in zip(t,coords,strict=True):
            feed.add(dict(id='A',t=float(stamp),lon=float(lon),lat=float(lat),h=float(h)))
        matches = list(links(clip['optical'],feed))
        return matches,coords[:,2]
    base = associate(0.)
    for field in FIELDS:
        for amount in (0.,*MAGNITUDES[field]):
            expected = amount*(-1)**seed
            step = np.where(elapsed>=ONSET,expected,0.)
            if amount and field in ('height_m','range_m'):
                axis = ray if field=='range_m' else np.array([0.,0.,1.])
                matches,heights = associate(step[:,None]*axis)
            else:
                matches,heights = base
            if field in ANGLES:
                meta = [{field:float(v)} for v in angle[:,ANGLES.index(field)]+step]
            else:
                meta = [dict(h=float(v)) for v in heights]
            events = list(observe(t,matches,meta,field))
            audit = verify(clip,matches)
            for r in score(events,audit,first,at+ONSET,at+END,expected,field):
                yield dict(amount=amount,**r)
