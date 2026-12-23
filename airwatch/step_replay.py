"""Replay paired report-jump fits over verified optical captures without onset hints."""
import argparse
from collections import deque
from pathlib import Path

import numpy as np

from flight import Fleet
from .cadence_campaign import ONSET,make_feed,signals
from .integrity import Integrity
from .recordings import read
from .reserve_protocol import digest,identifier
from .step_evidence import StepHistory


def packets(frames,feed,hz):
    """Each report gets one opportunity at the first subsequent camera exposure."""
    comparator = Integrity(hz)
    received = 0
    for i,frame in enumerate(frames):
        t = frame['t']
        observations = frame['observations']
        fresh = feed.snapshot(t)
        checks = comparator.step(t,observations,fresh)
        while received<len(feed.stamps['A']) and feed.stamps['A'][received]<=t:
            stamp = feed.stamps['A'][received]
            point = feed.points['A'][received]
            received += 1
            if point is None:
                continue
            candidate = None
            if fresh.get('A',{}).get('t')==stamp:
                for o,r in zip(observations,checks,strict=True):
                    if r['report_id']=='A' and 'residual' in r and r['support']!='competing':
                        candidate = o
            yield i,t,stamp,point,candidate


def events(frames,feed,hz,orders=(1,2)):
    """Publish a local score peak only after receiving the following packet."""
    detectors = {m:StepHistory(hz,order=m) for m in orders}
    records = {m:deque(maxlen=3) for m in orders}
    windows = {m:0 for m in orders}
    output = {m:[] for m in orders}
    frame_ids = {}
    for i,t,stamp,point,candidate in packets(frames,feed,hz):
        frame_ids[stamp] = i
        for m,detector in detectors.items():
            current = detector.step(stamp,point,candidate)
            batch = records[m]
            if current is None:
                batch.clear()
                continue
            windows[m] += 1
            mid = detector.history[detector.before]
            if mid.observation is not None:
                current['track'] = mid.observation['track']
                current['frame'] = frame_ids[mid.t]
            batch.append(current)
            if len(batch)==3:
                a,b,c = batch
                if b['report_jump'] and b['score']>a['score'] and b['score']>=c['score']:
                    output[m].append(dict(b,decision_s=t))
    return output,windows


def score(clip,state,delta,hz,case,seed,order,found,windows):
    """Compare the first post-change peak to the first transformed packet, never the best one."""
    onset = clip['optical'][0]['t']+ONSET
    j = int(np.searchsorted(state[1],onset))
    if case=='loss_side25':
        kept = np.flatnonzero(~state[-1][j:])
        if len(kept):
            j += int(kept[0])
        else:
            if found:
                raise ValueError('no displaced packet delivered for scoring')
    step_time = float(state[1][j])
    flags = [e for e in found if e['decision_s']>=onset]
    row = dict(weather=clip['weather'],actor=clip['actor'],phase=clip['phase'],seed=seed,hz=hz,
               case=case,order=order,windows=windows,pre=len(found)-len(flags),peaks=len(flags),
               peak_delay_s=None,onset_error_s=None,vector_error_m=None,peak_score=None,
               opt_status='no_peak',support=False,correct_link=False,span_error_m=None,
               event_aligned=False,expected_m=float(np.linalg.norm(delta[j])),
               east_m=None,north_m=None,up_m=None,estimated_m=None,
               time_guarded=False,min_step_m=None,implied_time_s=None)
    if not flags:
        return row
    e = flags[0]
    visual = e['visual']
    row.update(peak_delay_s=e['decision_s']-onset,onset_error_s=e['onset_s']-step_time,
               vector_error_m=float(np.linalg.norm(e['enu_m']-delta[j])),
               peak_score=e['score'],opt_status=visual['status'],support=e['transverse_supported'],
               event_aligned=bool(abs(e['onset_s']-step_time)<1.e-6),
               east_m=e['enu_m'][0],north_m=e['enu_m'][1],up_m=e['enu_m'][2],estimated_m=e['magnitude_m'],
               time_guarded=e['time_guarded'],min_step_m=e['min_step_m'],implied_time_s=e['implied_time_s'])
    if visual['status']=='available':
        frame = e['frame']
        linked = {o['track']:ref for o,ref in zip(clip['optical'][frame]['observations'],
                                                  clip['targets'][frame],strict=True)}
        row['correct_link'] = linked[e['track']]==clip['actor']
        if 'span_change_m' in visual:
            row['span_error_m'] = abs(visual['span_change_m']-float(delta[j]@state[4][j]))
    return row


def block(clip,fleet,name,hz,seed,cases):
    rng = int(identifier([name,seed,hz,'cadence836'])[:12],16)
    state = signals(fleet,clip,hz,rng)
    for case in cases:
        feed,delta = make_feed(state,case,(-1)**seed)
        found,windows = events(clip['optical'],feed,hz)
        for order in found:
            yield score(clip,state,delta,hz,case,seed,order,found[order],windows[order])


def verified_clip(folder,name):
    plan = read(folder/'plan.json')
    path = folder/(name+'.json')
    if digest(path)!=plan['clips'][name]:
        raise ValueError('camera data changed')
    return read(path)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('name')
    p.add_argument('--hz',type=int,choices=(1,2,5,10),default=5)
    a = p.parse_args()
    clip = verified_clip(a.folder,a.name)
    for r in block(clip,Fleet(),a.name,a.hz,0,
                   ('clean','noisy','delay','side10','side25','radial150','up10','drift2')):
        print(r['case'],r['order'],r['peaks'],r['opt_status'],r['support'],
              *(None if r[k] is None else round(r[k],3) for k in ('onset_error_s','vector_error_m')))
