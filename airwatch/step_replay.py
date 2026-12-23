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


def events(frames,feed,hz,orders=(1,2),opportunities=None):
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
                current['frames'] = [frame_ids[s.t] for s in detector.history]
            batch.append(current)
            if len(batch)==3:
                a,b,c = batch
                if opportunities is not None:
                    opportunities.setdefault(m,set()).add(b['onset_s'])
                if b['report_jump'] and b['score']>a['score'] and b['score']>=c['score']:
                    output[m].append(dict(b,decision_s=t))
    return output,windows


def score(clip,state,delta,hz,case,seed,order,found,windows,opportunities):
    """Compare the first post-change peak to the first transformed packet, never the best one."""
    onset = clip['optical'][0]['t']+ONSET
    delivered = (state[1]>=onset)&(state[1]<=clip['optical'][-1]['t'])
    if case=='loss_side25':
        delivered &= ~state[-1]
    j = int(np.argmax(delivered)) if delivered.any() else None
    step_time = float(state[1][j]) if j is not None else None
    flags = [e for e in found if e['decision_s']>=onset]
    guarded = next((e for e in flags if e['time_guarded']),None)
    row = dict(weather=clip['weather'],actor=clip['actor'],phase=clip['phase'],seed=seed,hz=hz,
               case=case,order=order,windows=windows,pre=len(found)-len(flags),peaks=len(flags),
               peak_delay_s=None,onset_error_s=None,vector_error_m=None,peak_score=None,
               opt_status='no_peak',support=False,correct_link=False,span_error_m=None,
               eligible=step_time in opportunities,delivered=j is not None,
               event_aligned=False,expected_m=float(np.linalg.norm(delta[j])) if j is not None else None,
               horizontal_error_m=None,vertical_error_m=None,right_error_m=None,plane_error_m=None,
               expected_enu_m=delta[j].tolist() if j is not None else None,
               effective_scale_m=None,scaled_error=None,visual_right_m=None,visual_up_m=None,
               visual_along_m=None,report_along_m=None,visual_score=None,
               guarded_delay_s=guarded['decision_s']-onset if guarded else None,
               guarded_aligned=bool(guarded and guarded['onset_s']==step_time),
               east_m=None,north_m=None,up_m=None,estimated_m=None,
               time_guarded=False,min_step_m=None,implied_time_s=None)
    if not flags:
        return row
    e = flags[0]
    visual = e['visual']
    row.update(peak_delay_s=e['decision_s']-onset,
               peak_score=e['score'],opt_status=visual['status'],support=e['transverse_supported'],
               effective_scale_m=e['noise_m']*max(1.,e['scatter']),
               event_aligned=e['onset_s']==step_time,
               east_m=e['enu_m'][0],north_m=e['enu_m'][1],up_m=e['enu_m'][2],estimated_m=e['magnitude_m'],
               time_guarded=e['time_guarded'],min_step_m=e['min_step_m'],implied_time_s=e['implied_time_s'])
    if j is not None:
        diff = e['enu_m']-delta[j]
        row.update(onset_error_s=e['onset_s']-step_time,vector_error_m=float(np.linalg.norm(diff)),
                   horizontal_error_m=float(np.linalg.norm(diff[:2])),vertical_error_m=abs(float(diff[2])))
        row['scaled_error'] = row['vector_error_m']/row['effective_scale_m']
    if visual['status']=='available':
        def correct(frame):
            linked = {o['track']:ref for o,ref in zip(clip['optical'][frame]['observations'],
                                                      clip['targets'][frame],strict=True)}
            return linked[e['track']]==clip['actor']
        row['correct_link'] = all(correct(f) for f in e['frames'])
        row.update(visual_right_m=visual['right_m'],visual_up_m=visual['up_m'],
                   report_along_m=visual['report_along_ray_m'],visual_along_m=visual.get('span_change_m'),
                   visual_score=visual['score'])
        if j is not None:
            ray,right = state[4][j],state[5][j]
            projected = np.array([right,np.cross(right,ray)])@delta[j]
            residual = [visual['right_m'],visual['up_m']]-projected
            row.update(right_error_m=abs(float(residual[0])),plane_error_m=float(np.linalg.norm(residual)))
            if 'span_change_m' in visual:
                row['span_error_m'] = abs(visual['span_change_m']-float(delta[j]@ray))
    return row


def block(clip,fleet,name,hz,seed,cases):
    rng = int(identifier([name,seed,hz,'cadence836'])[:12],16)
    state = signals(fleet,clip,hz,rng)
    for case in cases:
        feed,delta = make_feed(state,case,(-1)**seed)
        opportunities = {}
        found,windows = events(clip['optical'],feed,hz,opportunities=opportunities)
        for order in found:
            yield score(clip,state,delta,hz,case,seed,order,found[order],windows[order],
                        opportunities.get(order,set()))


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
