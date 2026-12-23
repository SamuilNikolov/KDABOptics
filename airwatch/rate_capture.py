"""Capture causal, fixed-lag bearing rates at every packet of a single report stream."""
from collections import deque

from .bearing_rate import RayHistory,WINDOWS
from .integrity import Integrity


class Capture:
    """Incremental single-report observer shared by the study and JSONL consumer."""
    def __init__(self,hz,report_id,windows=WINDOWS):
        self.history = RayHistory()
        self.links = Integrity(hz)
        self.report_id = report_id
        self.waiting = {w:deque() for w in windows}

    def clear(self,status):
        for w,q in self.waiting.items():
            while q:
                yield q.popleft()[0],w,dict(status=status)

    def step(self,frame,reports,packets):
        """Packets are (opaque token, time, position) since the preceding exposure."""
        t,obs = frame['t'],frame['observations']
        self.history.step(t,obs)
        checks = self.links.step(t,obs,reports)
        if any(r['report_id']==self.report_id and r['status'] in ('report_gap','ambiguous')
               for r in checks):
            yield from self.clear('link_interrupted')
        for token,stamp,point in packets:
            if point is None:
                yield from self.clear('link_interrupted')
                for w in self.waiting:
                    yield token,w,dict(status='invalid_position')
                continue
            match = next(((o,r) for o,r in zip(obs,checks,strict=True)
                          if r['report_id']==self.report_id and r.get('packet_t')==stamp),None)
            if match is None or match[1]['support']=='competing':
                status = 'competing' if match else 'no_link'
                for w in self.waiting:
                    yield token,w,dict(status=status)
            else:
                o,r = match
                metric = o.get('metric') or {}
                span = metric.get('range_m') if metric.get('method')=='frontal_span' else None
                track = o['track']
                for q in self.waiting.values():
                    q.append((token,stamp,track,self.links.links[track],span,t))
        for window,q in self.waiting.items():
            while q and q[0][1]+window/2<=t:
                token,stamp,track,link,span,exposure = q.popleft()
                if (self.links.links.get(track) is not link or not link.locked or link.key!=self.report_id
                        or t-link.packet>self.links.gap):
                    yield token,window,dict(status='link_expired')
                    continue
                result = self.history.at(track,stamp,window)
                yield token,window,dict(result,span_m=span,exposure_s=exposure)


def capture(frames,feed,hz,report_id='A'):
    """No references or velocity labels. Keep even packets with no usable observation."""
    engine = Capture(hz,report_id)
    stamps = feed.stamps[report_id]
    output = {(i,w):dict(status='no_exposure') for i in range(len(stamps)) for w in WINDOWS}
    i = 0
    for frame in frames:
        t = frame['t']
        pending = []
        while i<len(stamps) and stamps[i]<=t:
            pending.append((i,stamps[i],feed.points[report_id][i]))
            i += 1
        for index,w,result in engine.step(frame,feed.snapshot(t),pending):
            output[index,w] = result
    for index,w,result in engine.clear('end_of_recording'):
        output[index,w] = result
    return output


def verify_tracks(clip,estimates):
    """Downstream attribution audit only. Check every observation in each fitted interval."""
    by_track = {}
    for frame,targets in zip(clip['optical'],clip['targets'],strict=True):
        for o,ref in zip(frame['observations'],targets,strict=True):
            by_track.setdefault(o['track'],[]).append((frame['t'],ref))
    results = {}
    for key,r in estimates.items():
        if r['status']!='estimated':
            results[key] = r['status']
            continue
        refs = [v for t,v in by_track[r['track']] if r['first_s']<=t<=r['last_s']]
        if len(refs)!=r['count']:
            raise ValueError('mismatched exposure history')
        results[key] = ('wrong' if any(v and v!=clip['actor'] for v in refs) else
                        'unknown' if not all(refs) else 'verified')
    return results
