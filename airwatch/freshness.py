"""A single-camera report-time comparator for sparse, delayed and cached position fixes."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
import json
from math import hypot, isfinite, inf
from pathlib import Path
import sys

from .arrival import lines, seconds
from .integrity import Feed
from .rate_stream import velocity

RATES = (1, 2, 5, 10)
MAX_DELAY = 3.0
MAX_UNCERTAINTY = 2.0
FRAME_HOLD = .16
REORDER = .06
MAX_SAMPLE = .065
LIMIT = 12.0
SPEED = 90.0
EPS = 1e-7


def triple(values):
    a, b, c = values
    if not all(isfinite(v) for v in (a,b,c)):
        raise ValueError('expected three finite components')
    return float(a), float(b), float(c)


def basis(obs):
    x,y,z = triple(obs['ray_enu'])
    h = hypot(x,y)
    if abs(hypot(x,y,z)-1.)>1e-5 or h<1e-6:
        raise ValueError('expected a nonvertical unit bearing')
    return (triple(obs['eye_enu']), (x,y,z), (y/h,-x/h,0.), (-x*z/h,-y*z/h,h))


def measure(point, axes):
    eye, ray, right, up = axes
    x,y,z = (point[j]-eye[j] for j in range(3))
    def dot(u):
        return x*u[0]+y*u[1]+z*u[2]
    if dot(ray)<=0.:
        return None
    return dot(right),dot(up)


@dataclass(frozen=True)
class Fix:
    t: float
    arrival: float
    point: tuple | None
    uncertainty: float
    speed: tuple | None = None

    @property
    def due(self):
        return max(self.t+FRAME_HOLD, self.arrival+REORDER)


def decode(row, arrival, default):
    # t refers to the snapshot. position_t overrides it for cached fixes.
    stamp = seconds(row['t'])
    t = seconds(row.get('position_t',stamp))
    if t>stamp+EPS or stamp>arrival+EPS:
        raise ValueError('position time must precede snapshot and arrival')
    budget = seconds(row.get('age_uncertainty_s',default))
    if budget<0:
        raise ValueError('negative age uncertainty')
    feed = Feed()
    feed.add(dict(row,t=t))
    p = feed.points[row['id']][0]
    v = velocity(row)
    return Fix(t,arrival,None if p is None else triple(p),budget,None if v is None else triple(v))


class Camera:
    """Retain only optical directions, ordered by exposure, including blank frames."""
    def __init__(self):
        self.times = []
        self.frames = []

    def add(self, frame, now):
        t = seconds(frame['t'])
        if t>now+EPS or now-t>6.:
            return 'out_of_range'
        idx = bisect_left(self.times,t)
        obs = {}
        for o in frame['observations']:
            key = o['track']
            if type(key) not in (int,str) or key in obs or len(obs)>=256:
                raise ValueError('invalid or repeated optical track')
            obs[key] = basis(o)
        item = frame.get('epoch'), obs
        if idx<len(self.times) and self.times[idx]==t:
            if item==self.frames[idx]:
                return 'duplicate'
            self.frames[idx] = (None,{})
            return 'conflict'
        self.times.insert(idx,t)
        self.frames.insert(idx,item)
        cut = max(bisect_left(self.times,now-6.),len(self.times)-2048)
        if cut>0:
            del self.times[:cut], self.frames[:cut]
        return 'accepted'

    def window(self, start, end):
        # Choose the closest delivered exposure for each possible state time.
        stamps = self.times
        if not stamps:
            return []
        def nearest(t):
            i = bisect_left(stamps,t)
            if i and (i==len(stamps) or t-stamps[i-1]<=stamps[i]-t):
                i -= 1
            return i
        first,last = nearest(start),nearest(end)
        if abs(stamps[first]-start)>MAX_SAMPLE or abs(stamps[last]-end)>MAX_SAMPLE:
            return []
        span = []
        for i in range(first,last+1):
            t = stamps[i]
            a = start if i==first else .5*(t+stamps[i-1])
            b = end if i==last else .5*(t+stamps[i+1])
            dt = max(abs(t-a),abs(t-b))
            if dt>MAX_SAMPLE+EPS:
                return []
            span.append((t,dt,*self.frames[i]))
        return span

    def continuous(self,key,left,right):
        if right<=left:
            return False
        track,epoch,eye = key
        i,j = bisect_left(self.times,left),bisect_right(self.times,right)
        previous = left
        for k in range(i,j):
            stamp = self.times[k]
            e,obs = self.frames[k]
            if e!=epoch or stamp-previous>.25+EPS:
                return False
            if track in obs:
                if obs[track][0]!=eye:
                    return False
                previous = stamp
        return right-previous<=.25+EPS

    def compare(self, point, stamp, budget):
        span = self.window(stamp-budget,stamp)
        if not span:
            return {}
        results = {}
        for track,last in span[-1][3].items():
            epoch = span[-1][2]
            key = track,epoch,last[0]
            values = []
            for t,dt,e,obs in span:
                axes = obs.get(track)
                if e!=epoch or axes is None or axes[0]!=last[0]:
                    break
                v = measure(point,axes)
                if v is None:
                    break
                values.append((v,dt*SPEED))
            else:
                lower = min(hypot(*v)-width for v,width in values)
                upper = max(hypot(*v)+width for v,width in values)
                results[key] = dict(first_exposure_s=span[0][0],exposure_s=span[-1][0],
                    right_up_m=values[-1][0],magnitude_interval_m=(max(0.,lower),upper),
                    smallest_sample_m=min(hypot(*v) for v,_ in values))
        return results


def forecast(fix, previous, now):
    """A display estimate only. Synthetic positions must never supply extra votes."""
    age = now-fix.t
    if fix.speed is None or age<0 or age+fix.uncertainty>MAX_DELAY:
        return None
    acc = (0.,0.,0.)
    if previous and previous.speed and .08<=fix.t-previous.t<=2.25:
        a = tuple((x-y)/(fix.t-previous.t) for x,y in zip(fix.speed,previous.speed))
        if hypot(*a)<=6.:
            acc = a
    pos = tuple(p+v*age+.5*b*age**2 for p,v,b in zip(fix.point,fix.speed,acc))
    # Conditional on a 2 m/s velocity error, 6 m/s² acceleration and the speed limit.
    extra = SPEED*fix.uncertainty + 2*age + .5*(6+hypot(*acc))*age**2
    return dict(enu_m=pos,age_s=age,acceleration_mps2=acc,extra_allowance_m=extra)


class Monitor:
    """Require two association anchors and two independent, consistent indications."""
    def __init__(self, hz=1, method='continuous'):
        if hz not in RATES or method not in ('arrival','stamp','guarded','continuous'):
            raise ValueError('unsupported rate or method')
        self.method = method
        self.gap = max(1.,2.25/hz)
        self.reset()

    def reset(self):
        self.key = self.previous = self.vote = None
        self.anchors = 0
        self.last = self.exposure = -inf

    def push(self, fix, camera, now):
        t = fix.t
        out = dict(t=t,arrival_s=fix.arrival,decision_s=now,age_s=now-t,
                   age_uncertainty_s=fix.uncertainty,alert=False)
        if not fix.point or now-t>MAX_DELAY or fix.uncertainty>MAX_UNCERTAINTY:
            self.reset()
            return dict(out,status='no_fix' if not fix.point else 'stale')
        if t-self.last>self.gap+EPS:
            self.vote = None
        if t-self.last>(4.25 if self.method=='continuous' and self.anchors>=2 else self.gap)+EPS:
            self.reset()
        if self.previous and self.previous.point==fix.point:
            self.vote = None
            return dict(out,status='unchanged_fix')
        out['prediction'] = forecast(fix,self.previous,now)
        stamp = fix.arrival if self.method=='arrival' else t
        budget = fix.uncertainty if self.method in ('guarded','continuous') else 0.
        data = camera.compare(fix.point,stamp,budget)
        if self.key not in data or not camera.continuous(self.key,self.exposure,data[self.key]['exposure_s']):
            self.reset()
        candidates = [k for k,r in data.items() if r['magnitude_interval_m'][0]<=LIMIT]
        if len(candidates)>1 or (self.key and candidates and self.key not in candidates):
            self.reset()
            return dict(out,status='ambiguous')
        if self.key is None:
            if not candidates:
                return dict(out,status='unlinked' if data else 'no_coverage')
            self.key = candidates[0]
            self.start = data[self.key]['first_exposure_s']
        r = data[self.key]
        out['continued_after_gap'] = bool(self.anchors>=2 and t-self.last>self.gap+EPS)
        self.exposure = r['exposure_s']
        self.previous,self.last = fix,t
        self.start = min(self.start,r['first_exposure_s'])
        out.update(r,track=self.key[0],anchors=self.anchors,link_start_s=self.start)
        if candidates:
            self.anchors += 1
            self.vote = None
            status = 'age_compatible' if hypot(*r['right_up_m'])>LIMIT else 'within_allowance'
            return dict(out,status=status,anchors=self.anchors)
        if self.anchors<2:
            self.reset()
            return dict(out,status='insufficient_history')
        v = r['right_up_m']
        if self.vote:
            old,u = self.vote
            if sum(x*y for x,y in zip(u,v))>0:
                if t-old>=.18-EPS:
                    self.vote = t,v
                    return dict(out,status='discrepancy',alert=True,prior_vote_s=old)
                return dict(out,status='pending')
        self.vote = t,v
        return dict(out,status='pending')


class Stream:
    def __init__(self,target,hz=1,uncertainty=.6):
        if not isinstance(target,str) or not 0<len(target)<=80 or seconds(uncertainty)<0:
            raise ValueError('expected target ID and nonnegative age uncertainty')
        self.target,self.uncertainty = target,uncertainty
        self.monitor,self.camera = Monitor(hz),Camera()
        self.pending,self.counts = {},Counter()
        self.now = self.released = -inf
        self.latest_valid = None
        self.hz = hz

    def health(self):
        if self.latest_valid is None:
            return 'no_valid_fix'
        return 'stale' if self.now-self.latest_valid>max(1.,2.25/self.hz) else 'recent'

    def queue(self,fix):
        t = fix.t
        if t<=self.released:
            self.counts['old_or_repeat'] += 1
        elif fix.arrival-t>MAX_DELAY:
            self.counts['too_late'] += 1
        elif t in self.pending:
            old = self.pending[t]
            if (fix.point,fix.uncertainty)==(old.point,old.uncertainty):
                self.counts['duplicate'] += 1
            else:
                self.pending[t] = Fix(t,old.arrival,None,0.)
                self.counts['conflict'] += 1
        elif len(self.pending)>=128:
            self.counts['overflow'] += 1
        else:
            self.pending[t] = fix

    def ready(self,now,inclusive):
        for stamp in sorted(self.pending):
            fix = self.pending[stamp]
            if fix.due>now or (fix.due==now and not inclusive):
                break
            del self.pending[stamp]
            self.released = stamp
            yield fix

    def release(self,now,inclusive):
        for fix in self.ready(now,inclusive):
            result = self.monitor.push(fix,self.camera,now)
            if result['status'] in ('no_fix','stale'):
                self.latest_valid = None
            elif result['status']!='unchanged_fix':
                self.latest_valid = fix.t
            self.counts[result['status']] += 1
            yield dict(result,id=self.target)

    def run(self,events):
        for event in events:
            now = seconds(event['arrival_s'])
            if now<self.now:
                raise ValueError('expected nondecreasing arrivals')
            self.now = now
            kind = event['kind']
            yield from self.release(now,kind=='tick')
            if kind=='tick':
                continue
            row = event['data']
            if kind=='frame':
                self.counts['frame_'+self.camera.add(row,now)] += 1
            elif kind!='report':
                raise ValueError('unknown event kind')
            elif row['id']==self.target:
                self.queue(decode(row,now,self.uncertainty))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--events',type=Path)
    cli.add_argument('--id',required=True)
    cli.add_argument('--report-hz',type=int,choices=RATES,default=1)
    cli.add_argument('--uncertainty-ms',type=int,default=600)
    args = cli.parse_args()
    stream = Stream(args.id,args.report_hz,args.uncertainty_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream.run(lines(source)):
            print(json.dumps(row,allow_nan=False),flush=True)
    print(json.dumps(dict(stream.counts,pending_reports=len(stream.pending),health=stream.health())),file=sys.stderr)
