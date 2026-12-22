"""Optional publication filter. Tracker state, training and comparison remain independent."""
from collections import deque
from math import isfinite

from .recheck import early_margin,withhold,check_frame,frame_clearance


POLICIES = {'ramp2':2.,'ramp2_5':2.5,'ramp3':3.,'recent':3.,'observed':1.5,'half_rate':1.5}


def publication_options(p):
    fallback = p.add_mutually_exclusive_group()
    fallback.add_argument('--residual-fallback',action='store_true',help='also test the long motion silhouette on shared slow_search tracks')
    fallback.add_argument('--selective-fallback',action='store_true',help='skip backup silhouettes near the frame boundary or after a confident call')
    p.add_argument('--release-policy',choices=tuple(POLICIES),help='filter weak early labels after tracking')
    p.add_argument('--frame-margin',type=float,help='withhold type and pose near an edge, in box widths and heights')
    p.add_argument('--min-msl-m',type=float,help='withhold type and pose if the conditional altitude falls below this local MSL bound in metres')
    p.add_argument('--outline-coverage',type=float,help='minimum usable outline fraction in the preceding second, including this observation')


def request_backup(o,lens):
    """Keep a warm second history on uncertain tracks, with room around the crop."""
    if o['candidate'] is None or frame_clearance(o,lens.w,lens.h)<.25:
        return False
    if o['visual_model'] is None:
        return True
    first,second = sorted(o['model_scores'].values(),reverse=True)[:2]
    return first-second<.3


def select(short,long,consensus=False):
    """Keep a complete accepted observation or withhold. Never combine pose and class sources."""
    if short['track']!=long['track']:
        raise ValueError('track mismatch')
    if short['candidate']!=long['candidate']:
        if not consensus:
            return short
        result = dict(short)
        withhold(result)
        result.pop('retained',None)
        result.pop('sustained',None)
        result['residual_conflict'] = True
        return result
    if short['visual_model'] or not long['visual_model']:
        return short
    if long['visual_model']!=short['candidate']:
        raise ValueError('inconsistent confirmation')
    return dict(long,residual_fallback=True)


def interior(short,long,lens):
    """Reserve the fallback for observations with room around the predicted box."""
    extra = dict(long)
    check_frame(extra,lens.w,lens.h,.25)
    return select(short,extra)


class OutlineCoverage:
    """Measure the fraction of track observations yielding a usable silhouette."""
    def __init__(self,minimum):
        if not 0<minimum<=1:
            raise ValueError('outline coverage must be in (0, 1]')
        self.minimum = minimum
        self.samples = {}
        self.last = float('-inf')

    def step(self,observations,t):
        if not isfinite(t) or t<=self.last:
            raise ValueError('expected increasing exposure times')
        self.last = t
        self.samples = {k:q for k,q in self.samples.items() if t-q[-1][0]<=.45}
        for o in observations:
            key = o['track']
            q = self.samples.setdefault(key,deque())
            if key is None or (q and q[-1][0]==t) or o['type_method']!='silhouette':
                raise ValueError('expected unique silhouette tracks')
            while q and q[0][0]<=t-1.:
                q.popleft()
            q.append((t,o['candidate'] is not None))
            coverage = sum(usable for _,usable in q)/len(q)
            o['outline_coverage'] = coverage
            if coverage<self.minimum:
                o['outline_limited'] = True
                withhold(o)
                o.pop('retained',None)
                o.pop('sustained',None)


class ReleaseGuard:
    """Suppress uncertain early labels without feeding the decision back to the tracker."""
    def __init__(self,policy):
        if policy not in POLICIES:
            raise ValueError('unknown release policy')
        self.policy = policy
        self.history = {}
        self.last = float('-inf')

    def step(self,observations,t):
        if not isfinite(t) or t<=self.last:
            raise ValueError('expected increasing exposure times')
        interval = t-self.last
        self.last = t
        self.history = {k:entry for k,entry in self.history.items() if t-entry[1]<=.45}
        seen = set()
        for o in observations:
            key = o['track']
            if key is None or key in seen:
                raise ValueError('missing or repeated track')
            seen.add(key)
            start,_,n,q,observed = self.history.get(key,(t,t,0,deque(),0.))
            age = t-start
            # Credit the latest processed exposure interval only to tracks seen
            # now. Empty exposures advance the camera clock without warming a track.
            if age>0:
                observed += interval
            if self.policy in ('observed','half_rate'):
                age = min(age,observed*(2 if self.policy=='half_rate' else 1))
                o['supported_age_s'] = age
            scores = o['model_scores']
            if o['candidate'] is not None:
                n += 1
                if self.policy=='recent' and age<3.:
                    q.append((t,n,scores.copy()))
            while q and t-q[0][0]>.55:
                q.popleft()
            self.history[key] = (start,t,n,q,observed)
            label = o['visual_model']
            if label is None:
                continue
            if label!=o['candidate'] or label not in scores or len(scores)<2 or not all(map(isfinite,scores.values())):
                raise ValueError('invalid visual scores')
            if early_margin(scores,age,POLICIES[self.policy]):
                continue
            if self.policy=='recent' and q:
                # Estimate the contribution of new votes from the cumulative means.
                # The paired silhouette history must cover the entire warmup period.
                before,m,old = q[0]
                if t-before>=.4 and n-m>=4:
                    recent = {k:(n*v-m*old[k])/(n-m) for k,v in scores.items()}
                    if recent[label]-max(v for k,v in recent.items() if k!=label)>=.18:
                        continue
            withhold(o)
            o['release_withheld'] = True
            o.pop('retained',None)
            o.pop('sustained',None)
