"""Build an auditable, decision-timed KDAB comparison on the stored squall pass."""
from math import hypot

import numpy as np

from sitegeo import enu
from .arrival import ArrivalQueue
from .delivery_replay import arrivals, verified_inputs
from .integrity_study import axes
from .offset_case import prepare
from .reserve_protocol import digest, identifier
from .span_component_stream import stream as independent
from .track_stream import stream

TARGET = 'S04'


def point(report):
    return enu(*(report[k] for k in ('lon','lat','h')))


def project(rec,p):
    xy,visible = rec.lenses[0].project(p)
    if not visible:
        raise ValueError('projected point outside detail sensor')
    return xy.tolist()


def compare(root):
    source = root/'SingleOffset835'
    images, reports = verified_inputs(source)
    events = arrivals(images,reports,'prompt',0)
    # No evaluation reference or intervention schedule enters either consumer.
    output = list(stream(events,ArrivalQueue(.25),TARGET))
    size = list(independent(events,ArrivalQueue(.25),TARGET))
    identity = dict(events=identifier(events),track=identifier(output),scale=identifier(size))
    rec,frames,truth = prepare(root/'IntegrityInputs','Squall','departure','A320neo')
    if (identifier(images)!=identifier(frames) or truth['target']!=TARGET or len(reports)!=80
            or rec.fps!=30 or not np.allclose(rec.lenses[0].eye,truth['eye'],rtol=0,atol=.001)):
        raise ValueError('different sensor inputs')
    identity.update(capture=digest(rec.path/'Live.mp4'),truth=identifier(truth))
    start = frames[0]['t']
    video = []
    by_time = {}
    for f,o in zip(frames,[v for v in output if v['t'] is not None],strict=True):
        i = f['frame']
        if (f['t']!=o['t'] or o['simulated_flush'] or abs(rec.scene[i]-o['t'])>1.e-6
                or o['decision_s']-o['t']<.249999):
            raise ValueError('incorrect release time')
        video.append(dict(frame=i,when=o['decision_s']-start,stamp=f['t']-start,
                          observations=f['observations']))
        by_time[f['t']] = f
    positions = [(r,p) for r in output for p in r['reports']]
    rows = []
    for (r,p),q,ref in zip(positions,reports,truth['samples'],strict=True):
        if not (p['t']==q['t']==ref['t']==r['t']) or q['id']!=TARGET:
            raise ValueError('unaligned comparison')
        f = by_time[p['t']]
        source, = [v for v in ref['reports'] if v['id']==TARGET]
        actual,reported = point(source),point(q)
        delta = reported-actual
        basis = axes(actual,np.asarray(truth['eye']))
        transverse = hypot(basis['right']@delta,basis['up']@delta)
        region = p['regions']['fast']
        obs = next((o for o in f['observations'] if o['track']==p['track']),None)
        if obs:
            index = f['observations'].index(obs)
            if ref['reference'][index]!=TARGET:
                raise ValueError('unverified comparison in selected demonstration')
        score = region.get('center_m')
        rows.append(dict(frame=f['frame'],stamp=p['t']-start,when=r['decision_s']-start,
                         projected=project(rec,reported),actual=project(rec,actual),
                         optical=obs['anchor_px'] if obs else None,track=p['track'],
                         support=p['support'],injected_enu_m=delta.tolist(),truth_m=transverse,
                         measured_m=hypot(*score) if score is not None else None,
                         lower_m=region.get('lower_m'),persistent=region.get('persistent')))
    heights = []
    for a,b in zip([v for r in output for v in r['height']],size,strict=True):
        if a['t']!=b['t'] or a['decision_s']!=b['decision_s']:
            raise ValueError('different height clocks')
        if a['status']!='estimated':
            continue
        if a['estimate_m']!=b['bearing_height']['estimate_m']:
            raise ValueError('different height estimates')
        small,large = (next(v for v in a['conditional'] if v['cap_m']==d) for d in (50.,500.))
        sky = b['span']
        heights.append(dict(stamp=a['t']-start,first=a['from_s']-start,
                            when=a['decision_s']-start,estimate=a['estimate_m'],
                            low50=small['low_m'],high50=small['high_m'],
                            low500=large['low_m'],high500=large['high_m'],
                            history=a['links']['history_only'],samples=a['samples'],
                            span=sky['up']['estimate_m'] if sky['status']=='estimated' else None))
    return rec,video,rows,heights,identity


def summary(rows,heights):
    onset = next(v['stamp'] for v in rows if v['truth_m']>1.)
    end = next(v['stamp'] for v in rows if v['stamp']>onset and v['truth_m']<=1.)
    alert = next(v['when'] for v in rows if v['persistent'])
    cleared = next(v['when'] for v in rows if v['when']>alert and v['persistent'] is False)
    plateau = [v for v in rows if onset+2.<=v['stamp']<end]
    stable = [v for v in heights if onset<=v['first'] and v['stamp']<end]
    return dict(start_s=onset,stop_s=end,alert_s=alert,lag_s=alert-onset,cleared_s=cleared,
                all_packets=len(rows),steady_packets=len(plateau),
                transverse_m=float(np.median([r['measured_m'] for r in plateau])),
                expected_m=float(np.median([r['truth_m'] for r in plateau])),
                median_abs_error_m=float(np.median([abs(r['truth_m']-r['measured_m']) for r in plateau])),
                mean_fit_windows=len(stable),history_only=sum(r['history']==r['samples'] for r in stable),
                height_m=float(np.median([r['estimate'] for r in stable])),
                span_m=float(np.median([r['span'] for r in stable])),
                positive_50=sum(r['low50']>0 for r in stable),
                positive_500=sum(r['low500']>0 for r in stable))
