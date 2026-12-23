"""Downstream, single detail-camera integrity checks. No report enters visual inference."""
import argparse
from bisect import bisect_right
from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import groupby
import json
import math
from pathlib import Path
import socket
import sys
from time import monotonic

import numpy as np
from scipy.optimize import linear_sum_assignment

from sitegeo import llh
from .compare import Reports, separation
from .optical_velocity import Velocity

# Research settings for fast, synchronized reports. All persistence counts are packets.
GATE, MARGIN, ANGLE = .35, .08, .16
MAX_AGE, GAP, RETIRE, VISUAL_GAP = .065, .75, 2., .65
FIELDS = ('ground_speed_mps','vertical_speed_mps','heading_deg','pitch_deg','roll_deg')


class Feed:
    """Already decoded state vectors. Optional attitude and model are external metadata."""
    def __init__(self, bounded=False):
        self._positions = Reports()
        self.stamps = self._positions.stamps
        self.points = self._positions.points
        self.extra = defaultdict(list)
        self.bounded = bounded

    def add(self,row):
        if not isinstance(row,dict) or type(row.get('position_valid',True)) is not bool:
            raise ValueError('expected a state vector and optional boolean position_valid')
        key,t = row['id'],row['t']
        if (not isinstance(key,str) or not 0<len(key)<=80 or
                type(t) not in (int,float) or not math.isfinite(t)):
            raise ValueError('invalid report ID or time')
        extra = {k:row[k] for k in FIELDS if row.get(k) is not None}
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in extra.values()):
            raise ValueError('invalid supplemental measurement')
        if extra.get('ground_speed_mps',0)<0:
            raise ValueError('negative speed')
        if row.get('model') is not None:
            if not isinstance(row['model'],str) or not 0<len(row['model'])<=48:
                raise ValueError('invalid model')
            extra['model'] = row['model']
        if self.bounded and key not in self.stamps and len(self.stamps)>=256:
            raise ValueError('too many IDs')
        if row.get('position_valid',True):
            self._positions.add(row)
        else:
            if self.stamps[key] and t<=self.stamps[key][-1]:
                raise ValueError('non-increasing report time')
            self.stamps[key].append(t)
            self.points[key].append(None)
        self.extra[key].append(extra)
        if self.bounded:
            for series in (self.stamps,self.points,self.extra):
                del series[key][:-512]

    def snapshot(self,t):
        result = {}
        for key,ts in self.stamps.items():
            i = bisect_right(ts,t)-1
            if i>=0 and t-ts[i]<=MAX_AGE and self.points[key][i] is not None:
                result[key] = dict(t=ts[i],enu=self.points[key][i],**self.extra[key][i])
        return result

    def health(self,t,cohort=None,gap=GAP):
        status = {}
        for key in cohort or self.stamps:
            ts = self.stamps.get(key,())
            i = bisect_right(ts,t)-1
            if i<0:
                if cohort:
                    status[key] = 'not_seen'
                continue
            status[key] = ('silent' if t-ts[i]>=gap else
                           'position_unavailable' if self.points[key][i] is None else 'recent')
        return status


def motion(frames):
    """No runway constraint. A rejected speed fit supplies no speed evidence."""
    engine = Velocity('span')
    for f in frames:
        tracks = f['observations']
        rates = engine.step(f['t'],tracks)
        items = []
        for o in tracks:
            rate = rates[o['track']][1.5]
            items.append(dict(o,rate=rate if rate['status']=='accepted' else None))
        yield f,items


def residual(o,p,angle):
    eye = np.asarray(o['eye_enu'])
    distance = float(np.linalg.norm(p['enu']-eye))
    r = dict(angle_deg=angle,reported_range_m=distance,
             transverse_m=distance*math.sin(math.radians(angle)))
    ray = np.asarray(o['ray_enu'])
    right = np.cross(ray,[0.,0.,1.])
    norm = np.linalg.norm(right)
    if norm>1e-8:
        right /= norm
        r.update(report_right_m=float((p['enu']-eye)@right),
                 report_up_m=float((p['enu']-eye)@np.cross(right,ray)))
    if o.get('metric') is not None:
        m = o['metric']
        delta = np.subtract(m['enu_m'],p['enu'])
        r.update(horizontal_m=math.hypot(*delta[:2]),
                 height_m=float(m['ellipsoid_m']-llh(p['enu'])[2]),
                 range_m=float(m['range_m']-distance),
                 east_m=float(delta[0]),north_m=float(delta[1]))
    if o.get('visual_model') and p.get('model'):
        r['model_match'] = o['visual_model']==p['model']
    if o.get('rate'):
        for field,key in [('ground_speed_mps','speed_mps'),('vertical_speed_mps','climb_mps')]:
            if field in p:
                r[field] = o['rate'][key]-p[field]
    if o.get('attitude'):
        for field in FIELDS[2:]:
            if field in p:
                r[field] = (o['attitude'][field]-p[field]+180)%360-180
    return r


def bottleneck(cost):
    """Smallest achievable worst residual under any one-to-one assignment."""
    a = np.asarray(cost,float)
    if a.ndim!=2 or not 0<a.shape[0]<=a.shape[1] or not np.isfinite(a).all():
        raise ValueError('need a finite complete assignment')
    values = np.unique(a)
    lo,hi = 0,len(values)-1
    while lo<hi:
        mid = (lo+hi)//2
        bad = a>values[mid]
        if bad[linear_sum_assignment(bad)].any():
            lo = mid+1
        else:
            hi = mid
    return float(values[lo])


@dataclass
class Link:
    seen: float
    key: str = ''
    packet: float = -math.inf
    votes: int = 0
    angular: int = 0
    radial: int = 0

    @property
    def locked(self):
        return self.votes>=4


class Integrity:
    """Input at exposure time, with earlier or exact packets in a short alignment window."""
    def __init__(self,report_hz=5):
        if report_hz not in (1,2,5,10):
            raise ValueError('unsupported report rate')
        self.gap = max(GAP,1.5/report_hz)
        self.links = {}
        self.last = -math.inf
        self.group = ()
        self.confirmed = 0
        self.swaps = 0
        self.newest = -math.inf
        self.recent = {}

    def step(self,t,observations,reports):
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('non-increasing frame time')
        if any(not 0<=t-p['t']<=MAX_AGE for p in reports.values()):
            raise ValueError('unaligned report')
        if len({o['track'] for o in observations})!=len(observations):
            raise ValueError('duplicate visual track')
        self.last = t
        self.links = {k:v for k,v in self.links.items()
                      if t-v.seen<VISUAL_GAP and (not v.key or t-v.packet<RETIRE)}
        reserved = {v.key for v in self.links.values() if v.locked}
        # A unique nearest neighbor in BOTH directions is required. Even a locked
        # competitor can make the geometry ambiguous. Never remap a locked track.
        self.recent.update(reports)
        self.recent = {k:p for k,p in self.recent.items() if t-p['t']<=.3}
        distances = {o['track']:{k:separation(o,p['enu']) for k,p in self.recent.items()}
                     for o in observations}
        result = []
        for o in observations:
            track = o['track']
            link = self.links.setdefault(track,Link(t))
            if t-link.seen>.26 or t-link.packet>self.gap:
                link.angular = link.radial = 0
                if not link.locked:
                    link.votes = 0
            link.seen = t
            d = distances[track]
            nearest = min(reports,key=d.get) if reports else None
            def contested(k):
                return (any(v<=d[k]+MARGIN for a,v in d.items() if a!=k) or
                        any(ds[k]<=d[k]+MARGIN for j,ds in distances.items() if j!=track))
            row = dict(track=track,report_id=None,status='unassociated',support='none')
            result.append(row)
            if not link.locked:
                if nearest is None:
                    row['status'] = 'no_aligned_report'
                    continue
                if d[nearest]>GATE or nearest in reserved or contested(nearest):
                    link.votes = 0
                    row['status'] = 'outside_gate' if d[nearest]>GATE else 'ambiguous'
                    continue
                stamp = reports[nearest]['t']
                if nearest!=link.key:
                    link.key,link.votes,link.packet = nearest,1,stamp
                elif stamp>link.packet:
                    link.votes += 1
                    link.packet = stamp
                if not link.locked:
                    row['status'] = 'acquiring'
                    continue
            elif link.key not in reports or reports[link.key]['t']<=link.packet:
                row.update(report_id=link.key,support='history_only',age_s=t-link.packet,
                           status='report_gap' if t-link.packet>=self.gap else 'awaiting_packet')
                continue
            k = link.key
            p = reports[k]
            link.packet = p['t']
            r = residual(o,p,d[k])
            alternative = min((v for a,v in d.items() if a!=k),default=None)
            other = min((ds[k] for j,ds in distances.items() if j!=track),default=None)
            support = ('competing' if contested(k) else
                       'history_only' if d[k]>GATE else 'unique')
            row.update(report_id=k,support=support,packet_t=p['t'],age_s=t-p['t'],residual=r,
                       alternative_report_deg=alternative,alternative_track_deg=other)
            if support=='competing':
                link.angular = link.radial = 0
                row['status'] = 'ambiguous'
                continue
            link.angular = link.angular+1 if d[k]>ANGLE else 0
            # Only a conditional scale warning. Never let a poor span fit assert identity.
            scale = 'range_m' in r and abs(r['range_m'])>max(150.,.12*o['metric']['range_m'])
            link.radial = link.radial+1 if scale else 0
            row['status'] = ('angular_mismatch' if link.angular>=3 else
                             'conditional_range_mismatch' if link.radial>=3 else
                             'pending' if link.angular or link.radial else 'within_bearing_gate')
        return result

    def frame(self,t,observations,reports):
        checks = self.step(t,observations,reports)
        locked = [r for r in checks if r['report_id']]
        group = tuple(sorted((r['track'],r['report_id']) for r in locked))
        scene = dict(status='no_lock',tracks=len(group))
        if group!=self.group or t-self.newest>self.gap:
            self.group = group
            self.confirmed = self.swaps = 0
            self.newest = -math.inf
        if any(r['status']=='report_gap' for r in locked):
            scene['status'] = 'report_gap'
        elif locked:
            scene['status'] = 'awaiting_coherent_reports'
            # Only coherent groups can vote. Every member needs a distinct packet.
            if all('residual' in r and r['packet_t']>self.newest for r in locked):
                self.newest = max(r['packet_t'] for r in locked)
                by_track = {o['track']:o for o in observations}
                keys = sorted(reports)
                cost = np.array([[separation(by_track[k],reports[j]['enu']) for j in keys]
                                 for k,_ in group])
                best = bottleneck(cost)
                fixed = max(r['residual']['angle_deg'] for r in locked)
                # A close alternative may hide a movement of one or more identities.
                self.confirmed = self.confirmed+1 if best>ANGLE else 0
                self.swaps = self.swaps+1 if fixed>ANGLE and best<=ANGLE else 0
                scene.update(best_worst_deg=best,history_worst_deg=fixed,
                             status=('set_mismatch' if self.confirmed>=3 else
                                     'identity_conflict' if self.swaps>=3 else
                                     'pending' if fixed>ANGLE else
                                     'ambiguous' if any(r['support']=='competing' for r in locked)
                                     else 'within_bearing_gate'))
        return checks,scene


def stream(frames,feed,cohort=None,trusted_until=None,report_sigma_m=3.,report_correlation=.9,
           clock_bound_s=.25,report_hz=5):
    """One independent comparison per camera epoch."""
    from .evidence import Cohort
    from .attribution import Attribution
    from .displacement import LinkedOffsets
    if cohort and report_hz!=5:
        raise ValueError('fixed cohort analysis requires synchronized 5 Hz packets')
    for _,group in groupby(frames,key=lambda f:f.get('epoch')):
        history = Integrity(report_hz)
        attribution = Attribution(trusted_until)
        offsets = LinkedOffsets(report_sigma_m,report_correlation,clock_bound_s,report_hz)
        evidence = Cohort(cohort) if cohort else None
        for frame,enriched in motion(group):
            t = frame['t']
            reports = feed.snapshot(t)
            checks,scene = history.frame(t,enriched,reports)
            offsets.update(t,enriched,checks,reports)
            attribution.update(t,checks,scene)
            matched = {r['report_id'] for r in checks}
            result = dict(frame,integrity=checks,scene_check=scene,unmatched=sorted(set(reports)-matched),
                          report_health=feed.health(t,cohort,history.gap))
            if evidence:
                result['cohort_check'] = evidence.step(t,enriched,reports,checks)
            yield result


def listen(source,feed,port):
    """Receive only on loopback. Buffer short video records to allow late packet arrival."""
    pending = deque()
    rejected = 0
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind(('127.0.0.1',port))
        sock.setblocking(False)
        for f in source:
            for _ in range(128):
                try:
                    data = sock.recv(65535)
                    if len(data)>4096:
                        raise ValueError('oversize packet')
                    feed.add(json.loads(data))
                except BlockingIOError:
                    break
                except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
                    rejected += 1
            now = monotonic()
            pending.append((now,f))
            while pending and (now-pending[0][0]>=.25 or len(pending)>256):
                yield dict(pending.popleft()[1],rejected_packets=rejected)
        while pending:
            yield dict(pending.popleft()[1],rejected_packets=rejected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frames',type=Path,help='JSONL from airwatch.run, default stdin')
    parser.add_argument('--cohort',nargs='+',help='fixed complete list of synchronized report IDs')
    parser.add_argument('--trusted-until',type=float,help='end of an independently trusted start interval')
    parser.add_argument('--report-sigma-m',type=float,default=3.,help='assumed per-axis report std dev in metres')
    parser.add_argument('--report-correlation',type=float,default=.9,help='assumed 200 ms noise correlation')
    parser.add_argument('--clock-bound-s',type=float,default=.25,help='maximum timing uncertainty in seconds')
    parser.add_argument('--report-hz',type=int,choices=(1,2,5,10),default=5,
                        help='expected position rate per aircraft, independent of camera FPS')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--reports',type=Path)
    source.add_argument('--report-port',type=int)
    args = parser.parse_args()
    feed = Feed(bounded=bool(args.report_port))
    if args.reports:
        with args.reports.open(encoding='utf-8-sig') as f:
            for line in f:
                if line.strip():
                    feed.add(json.loads(line))
    elif not 1<=args.report_port<=65535:
        parser.error('invalid UDP port')
    with args.frames.open(encoding='utf-8-sig') if args.frames else sys.stdin as f:
        frames = (json.loads(line) for line in f if line.strip())
        if args.report_port:
            frames = listen(frames,feed,args.report_port)
        for row in stream(frames,feed,args.cohort,args.trusted_until,args.report_sigma_m,
                          args.report_correlation,args.clock_bound_s,args.report_hz):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)


if __name__=='__main__':
    main()
