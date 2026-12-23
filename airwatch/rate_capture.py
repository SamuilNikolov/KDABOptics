"""Capture causal, fixed-lag bearing rates at every packet of a single report stream."""
from collections import deque

from .bearing_rate import RayHistory,WINDOWS
from .integrity import Integrity


def capture(frames,feed,hz,report_id='A'):
    """No references or velocity labels. Keep even packets with no usable observation."""
    history = RayHistory()
    links = Integrity(hz)
    waiting = {w:deque() for w in WINDOWS}
    stamps = feed.stamps[report_id]
    output = {(i,w):dict(status='no_exposure') for i in range(len(stamps)) for w in WINDOWS}
    i = 0
    for frame in frames:
        t,obs = frame['t'],frame['observations']
        history.step(t,obs)
        checks = links.step(t,obs,feed.snapshot(t))
        uncertain = any(r['report_id']==report_id and r['status'] in ('report_gap','ambiguous')
                        for r in checks)
        if uncertain:
            for w,q in waiting.items():
                while q:
                    output[q.popleft()[0],w] = dict(status='link_interrupted')
        while i<len(stamps) and stamps[i]<=t:
            stamp = stamps[i]
            if feed.points[report_id][i] is None:
                for w,q in waiting.items():
                    while q:
                        output[q.popleft()[0],w] = dict(status='link_interrupted')
                    output[i,w] = dict(status='invalid_position')
                i += 1
                continue
            match = next(((o,r) for o,r in zip(obs,checks,strict=True)
                          if r['report_id']==report_id and r.get('packet_t')==stamp),None)
            if match is None or match[1]['support']=='competing':
                status = 'competing' if match else 'no_link'
                for w in WINDOWS:
                    output[i,w] = dict(status=status)
            else:
                o,r = match
                metric = o.get('metric') or {}
                span = metric.get('range_m') if metric.get('method')=='frontal_span' else None
                track = o['track']
                for w in WINDOWS:
                    output[i,w] = dict(status='end_of_recording')
                    waiting[w].append((i,track,links.links[track],span,t))
            i += 1
        for window,q in waiting.items():
            while q and stamps[q[0][0]]+window/2<=t:
                index,track,link,span,exposure = q.popleft()
                if (links.links.get(track) is not link or not link.locked or link.key!=report_id
                        or t-link.packet>links.gap):
                    output[index,window] = dict(status='link_expired')
                    continue
                result = history.at(track,stamps[index],window)
                output[index,window] = dict(result,span_m=span,exposure_s=exposure)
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
