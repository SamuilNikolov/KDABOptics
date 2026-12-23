"""Single-aircraft relative slant range study on independently tracked image sequences."""
from collections import defaultdict

import numpy as np

from sitegeo import llh
from .cadence_campaign import END,ONSET,make_feed,signals
from .gap_evidence import aligned
from .integrity import Feed
from .range_contrast import METHODS,SIZES
from .range_monitor import Monitor
from .reserve_protocol import identifier

HZ = 5
RADIAL = (25,50,100,150)
CASES = ('noisy','delay','side25',*('radial'+str(m) for m in RADIAL))
RULES = ('size','joint')


def intervention(draw,case,sign):
    if case not in CASES or sign not in (-1,1):
        raise ValueError('unsupported range case')
    if not case.startswith('radial'):
        return make_feed(draw,case,sign)[0],0
    amount = int(case[6:])*sign
    elapsed,t,pos,_,ray,_,noise,_ = draw
    points = llh(pos+noise+ray*(amount*(elapsed>=ONSET))[:,None])
    feed = Feed()
    for stamp,(lon,lat,h) in zip(t,points,strict=True):
        feed.add(dict(id='A',t=float(stamp),lon=float(lon),lat=float(lat),h=float(h)))
    return feed,amount


def observe(frames,feed):
    engine = Monitor()
    by_arm = defaultdict(list)
    for packet in aligned(frames,feed,HZ):
        for r in engine.push(packet):
            by_arm[r['half'],r['method']].append(r)
    return by_arm


def crossing(r,rule):
    if rule=='joint':
        return r['status']=='consistent'
    if rule!='size':
        raise ValueError('unknown rule')
    sample = r['sample']
    return (sample['status']=='available' and
            abs(sample['change_m'])>=max(25.,3.*sample['scatter_m']))


def score(events,targets,first,at,end):
    """Do not use a later, better match if the first post-onset alarm was wrong."""
    def verified(r):
        s = r['sample']
        return s['status']=='available' and all((i,s['track']) in targets for i in s['frames'])

    for n in SIZES:
        for method in METHODS:
            rows = [r for r in events[n,method] if r['decision_s']<end]
            exact = next(r for r in rows if r['onset_s']==first)
            known = exact['sample']
            ok = verified(exact)
            after = [r for r in rows if r['decision_s']>=at]
            for rule in RULES:
                early = any(crossing(r,rule) for r in rows if r['decision_s']<at)
                alert = next((r for r in after if crossing(r,rule)),None)
                yield dict(half=n,method=method,rule=rule,early=early,
                           windows=len(after),available=sum(verified(r) for r in after),
                           known_status=known['status'] if ok or known['status']!='available' else 'wrong_track',
                           known_m=known['change_m'] if ok else None,
                           known_scatter_m=known['scatter_m'] if ok else None,
                           known_alert=bool(ok and crossing(exact,rule)),
                           peak_m=exact['jump']['range_m'] if exact['jump'] and ok else None,
                           delay_s=alert['decision_s']-at if alert else None,
                           onset_error_s=alert['onset_s']-first if alert else None,
                           change_m=alert['sample']['change_m'] if alert else None,
                           verified=bool(alert and verified(alert)))


def block(fleet,clip,seed):
    """Match report draws to Pose843. Restrict reference access to evaluation."""
    actor = clip['actor']
    rng = int(identifier(['pose843',actor,clip['phase'],seed])[:12],16)
    draw = signals(fleet,clip,HZ,rng)
    frames = clip['optical']
    start = frames[0]['t']
    first = draw[1][np.searchsorted(draw[0],ONSET)]
    for case in CASES:
        feed,expected = intervention(draw,case,(-1)**seed)
        events = observe(frames,feed)
        targets = {(i,o['track']) for i,(f,labels) in enumerate(zip(frames,clip['targets'],strict=True))
                   for o,label in zip(f['observations'],labels,strict=True) if label==actor}
        for row in score(events,targets,first,start+ONSET,start+END):
            yield dict(case=case,expected_m=expected,**row)
