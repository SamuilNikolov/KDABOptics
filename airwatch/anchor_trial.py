"""Freeze the first two-vote response and audit how recently the report matched the camera."""
import numpy as np

from . import recorded_startup_campaign as camera
from .compare import separation
from .integrity import GATE
from .rapid_scale import Rapid, project
from .recorded_region import ONSET, END, attribution
from .reserve_protocol import identifier

METHODS = ('fast','peak')
LIMITS = (0.,.5,1.,2.,4.,8.)
VISIBILITY = ('continuous','brief','expired','cold')
EXTRA = ('side5','side15','side50','side100','side250','side500')
CASES = (*camera.CASES,*EXTRA)


def optical(frames,profile):
    """Withhold all observations in a prescribed interval, keeping the original frame indices."""
    if profile=='continuous':
        return frames
    a,b = dict(brief=(ONSET-.2,ONSET+.2),expired=(ONSET-1.,ONSET+1.),
               cold=(0.,ONSET))[profile]
    start = frames[0]['t']
    return [dict(f,observations=[]) if a<=f['t']-start+1.e-7<b else f for f in frames]


def reports(state,case,sign):
    if case in camera.CASES:
        return camera.recorded_feed(state,case,sign)
    if case not in EXTRA or sign not in (-1,1):
        raise ValueError('unknown spatial intervention')
    delta = state[5]*(sign*int(case[4:]))
    delta[state[0]<ONSET] = 0.
    changed = list(state)
    changed[6] = state[6]+delta
    return camera.recorded_feed(changed,'noisy',sign)[0],delta


class Anchors:
    """Track two ages. An interrupted measurement can retain an older association."""
    def __init__(self):
        self.last = self.continuous = None
        self.key = None

    def push(self,i,p,geometry_count):
        if p.observation is None or p.point is None:
            self.continuous = None
            return None
        key = p.epoch,p.observation['track']
        if self.key!=key:
            self.key = key
            self.last = self.continuous = None
        if geometry_count<=1:
            self.continuous = None
        # aligned already removed competing or absent associations. The same
        # separation then distinguishes a unique match from a retained lock.
        if separation(p.observation,p.point)<=GATE:
            self.last = i
            self.continuous = i if geometry_count else None
        return self.last,self.continuous


def observe(frames,feed):
    monitor = Rapid()
    anchors = Anchors()
    records = {m:[] for m in METHODS}
    ages = []
    for i,p in enumerate(camera.aligned(frames,feed,5)):
        r = monitor.push(p)
        ages.append(anchors.push(i,p,len(monitor.geometry.q)))
        for m in METHODS:
            records[m].append((p,project(p,r,m)))
    return records,ages


def bridge(clip,frames,track,first,last):
    """Audit actually visible observations only, with no interpolation across occlusion."""
    refs = []
    for j in range(first,last+1):
        for o,v in zip(clip['optical'][j]['observations'],clip['targets'][j],strict=True):
            if frames[j]['observations'] and o['track']==track:
                refs.append(v)
    if not refs:
        raise ValueError('empty track audit')
    if any(v and v!=clip['actor'] for v in refs):
        return 'wrong'
    return 'verified' if all(refs) else 'unknown'


def evidence(clip,frames,state,truth,history,ages,score):
    elapsed = state[0]
    flags = list(attribution(clip,history))
    start = frames[0]['t']
    seen = pre = unique = 0
    first = None
    for i,(p,a) in enumerate(history):
        if p.available>=start+END:
            continue
        if elapsed[i]<ONSET:
            pre += flags[i]=='verified'
            continue
        if p.observation is not None:
            seen += 1
            unique += ages[i][0]==i
        if first is not None or not a.get('persistent'):
            continue
        prev,b = history[i-1]
        if not i or prev.epoch!=p.epoch or b.get('status')!='measured':
            raise ValueError('no matching earlier vote')
        linked = [ages[j][0] for j in (i-1,i)]
        continuous = [ages[j][1] for j in (i-1,i)]
        def oldest(indices):
            if None in indices:
                return None
            return max(history[j][0].stamp-history[k][0].stamp
                       for j,k in zip((i-1,i),indices,strict=True))
        left = min(i-b['samples'],i+1-a['samples'])
        first_index = min([left]+[v for v in linked if v is not None])
        label = bridge(clip,frames,p.observation['track'],history[first_index][0].frame,p.frame)
        check = flags[i-1]==flags[i]=='verified'
        expected = truth[i+1-a['samples']:i+1].mean(axis=0)
        observed = np.array(a['center_m'])
        target = float(np.linalg.norm(expected))
        first = dict(t=p.available-start-ONSET,verified=check,bridge=label,
                     current_m=float(np.linalg.norm(truth[i])),
                     current_error_m=float(np.linalg.norm(observed-truth[i])),
                     estimate_m=float(np.linalg.norm(observed)),lower_m=a['lower_m'],
                     age_s=oldest(linked),continuous_s=oldest(continuous),
                     only_history=all(ages[j][0]!=j for j in range(left,i+1)),
                     unique_votes=int(linked[0]==i-1)+int(linked[1]==i),
                     pre_anchor=all(k is not None and elapsed[k]<ONSET for k in linked),
                     signed=bool(target>=.1 and expected@observed>0.),
                     target_m=target,error_m=float(np.linalg.norm(observed-expected)))
    if (score['raw_s']!=(first['t'] if first else None) or
            score['verified_s']!=(first['t'] if first and first['verified'] else None)):
        raise ValueError('changed first response')
    return dict(pre=pre,seen=seen,unique=unique,first=first)


def block(fleet,clip,spec):
    seed = spec['seed']
    state = camera.signals(fleet,clip,5,int(identifier([spec['clip'],seed,5,'cadence836'])[:12],16))
    frames = optical(clip['optical'],spec['profile'])
    for case in CASES:
        feed,delta = reports(state,case,(-1)**seed)
        records,ages = observe(frames,feed)
        truth = camera.reference(state,delta,case)
        for m,history in records.items():
            ref = camera.score(clip,state,truth,history)
            extra = evidence(clip,frames,state,truth,history,ages,ref)
            yield dict(case=case,method=m,baseline=identifier(dict(case=case,method=m,**ref)),
                       early=ref['early'],verified=ref['counts'].get('verified',0),**extra)
