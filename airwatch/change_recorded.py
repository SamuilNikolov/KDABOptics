"""Audit first decisions of the online change reporter against withheld clip references."""
import numpy as np

from . import anchor_trial as prior
from .anchor_trial import CASES,ONSET,END,camera
from .change_stream import Reporter
from .joint_change import POLICIES,SPLIT
from .recorded_region import attribution
from .reserve_protocol import identifier


def observe(frames,feed):
    """Consume the same aligned packet stream without access to the clip labels."""
    engine = Reporter()
    for p in camera.aligned(frames,feed,5):
        if p.observation is None or p.point is None:
            status = 'none'
        else:
            angle = prior.separation(p.observation,p.point)
            status = 'unique' if angle<=prior.GATE else 'history_only'
        yield p,engine.push(p,status)


def evaluate(clip,frames,case,state,delta,records):
    elapsed,stamps = state[:2]
    start = frames[0]['t']
    if [p.stamp for p,_ in records]!=list(stamps[:len(records)]):
        raise ValueError('changed report clock')
    packets = [p for p,_ in records]
    values = [r for _,r in records]
    history = [(p,r['peak']) for p,r in records]
    labels = list(attribution(clip,history))
    truth = camera.reference(state,delta,case)
    onset = int(np.searchsorted(elapsed,ONSET))
    enu = delta[onset].copy()
    if case in ('mixed','delay'):
        enu -= state[3][onset]-state[2][onset]
    verified = sum(labels[i]=='verified' and elapsed[i]>=ONSET and p.available<start+END
                   for i,p in enumerate(packets))
    indices = {p.stamp:i for i,p in enumerate(packets)}

    def bridge(i,left):
        return prior.bridge(clip,frames,packets[i].observation['track'],
                            packets[left].frame,packets[i].frame)

    def first(i,method):
        p,r = records[i]
        g = r['peak']
        prev = values[i-1]
        if i==0 or labels[i-1] not in ('wrong','unknown','verified') or p.epoch!=packets[i-1].epoch:
            raise ValueError('missing preceding measurement')
        left = min(i+1-g['samples'],i-prev['peak']['samples'])
        anchor_age = [a['since_unique_s'] for a in (prev,r)]
        for j,age in zip((i-1,i),anchor_age,strict=True):
            if age is not None:
                k = int(np.argmin(abs(stamps[:j+1]-(packets[j].stamp-age))))
                if abs(packets[j].stamp-packets[k].stamp-age)>1.e-7:
                    raise ValueError('missing anchor packet')
                left = min(left,k)
        estimate = np.asarray(g['center_m'])
        reference = truth[i+1-g['samples']:i+1].mean(axis=0)
        def error(x,y):
            return float(np.linalg.norm(x-y))
        change = next((f for f in r['changes'] if method in f['methods']),None)
        fit = None
        if change:
            j = indices[change['onset_s']]
            left = min(left,j-SPLIT)
            if j<SPLIT or indices[change['fitted_s']]!=j+2 or not 2<=i-j<=9:
                raise ValueError('stale or unsupported jump')
            fit = dict(exact=j==onset,offset_s=float(stamps[j]-stamps[onset]),
                       optical_error=error(np.array(change['optical_jump_right_up_m']),truth[onset]),
                       jump_error=error(np.array(change['report_jump_enu_m']),enu),
                       mean_error=error(estimate,truth[onset]),unique=change['jump_links']['unique'])
        label = bridge(i,left)
        follow = None
        # A quiet pre-period ensures the first active packet started a new episode.
        # Never search for a better later estimate after loss of optical support.
        for k in range(i+1,len(records)):
            q,a = records[k]
            if q.available>=start+END:
                break
            update = next((b for b in a['followups'] if b['first_s']==p.stamp
                           and method in b['methods']),None)
            if update:
                if update['status']=='measured':
                    follow = dict(label=bridge(k,left),t=q.available-start-ONSET,
                                  error=error(np.asarray(update['center_m']),truth[k]))
                break
        return dict(t=p.available-start-ONSET,bridge=label,fit=fit,follow=follow,
                    verified=labels[i]==labels[i-1]=='verified',
                    signed=bool(np.linalg.norm(reference)>=.1 and estimate@reference>0.),
                    age_s=max(anchor_age) if None not in anchor_age else None,
                    current_error=error(estimate,truth[i]),rolling_error=error(estimate,reference))

    for m in POLICIES:
        hits = [i for i,(p,r) in enumerate(records) if p.available<start+END and m in r.get('active',())]
        after = next((i for i in hits if i>=onset),None)
        yield dict(case=case,method=m,early=any(i<onset for i in hits),verified=int(verified),
                   first=None if after is None else first(after,m))


def block(fleet,clip,spec):
    seed = spec['seed']
    state = camera.signals(fleet,clip,5,int(identifier([spec['clip'],seed,5,'cadence836'])[:12],16))
    frames = prior.optical(clip['optical'],spec['profile'])
    for case in CASES:
        feed,delta = prior.reports(state,case,(-1)**seed)
        records = list(observe(frames,feed))
        yield from evaluate(clip,frames,case,state,delta,records)
