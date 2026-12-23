"""Time-window optical bounds on synthetic camera tracks. No assigned report IDs."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import clock_window as model,gate_camera as camera,local_replay,sight_trial
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT
from .step_replay import verified_clip

CASES = (*sight_trial.CASES,'ahead','up25','up50','delay_side25','ahead_side25')
CONTROLS = ('noisy','delay','ahead','radial150')
K = slice(35,79)
FIXED = 20
TOL = 1.e-6


def design(source):
    previous,jobs = sight_trial.design(source)
    files = dict(previous['code'])
    for path in ('airwatch/window_camera.py','airwatch/clock_window.py','docs/CLOCK_WINDOW.md'):
        files[path] = fingerprint_file(PROJECT/path)
    return dict(experiment='window908',split='development',code=files,clips=previous['clips'],
                tasks=previous['tasks'],profiles=previous['profiles'],cases=list(CASES),
                fixed=FIXED,clock=model.CLOCK,speed=model.SPEED,angle=model.ANGLE,grid=len(model.GRID),
                minimum=model.MINIMUM,methods=list(model.METHODS),noise=list(model.NOISE)),jobs


def inputs(fleet,clip,spec):
    state = camera.measurements(fleet,clip,spec)
    elapsed,t,p,late,_,right = state[:6]
    forward = fleet.at(t+.2)[clip['actor']][:,:3]
    sign = (-1)**spec['seed']
    reports,base,offset,shifts = [],[],[],[]
    for name in CASES:
        dt = -.2 if name in ('delay','mixed','delay_side25') else .2 if name.startswith('ahead') else 0.
        origin = late if dt<0 else forward if dt>0 else p
        if name in sight_trial.CASES:
            feed,d = camera.base.prior.reports(state,name,sign)
            shift = d-(origin-p)
        else:
            shift = np.zeros_like(p)
            if name.startswith('up'):
                shift[:,2] = sign*int(name[2:])
            elif name.endswith('_side25'):
                shift = sign*25.*right
            changed = list(state)
            changed[2] = np.where((elapsed>=7.)[:,None],origin+shift,p)
            feed,_ = camera.base.prior.reports(changed,'noisy',sign)
        reports.append(feed.points['A'][K])
        base.append(origin[K])
        offset.append(dt)
        shifts.append(shift[K])
    return t[K],np.stack(reports),np.stack(base),np.array(offset),np.stack(shifts)


def assumptions(fleet,clip,w,origin,dt):
    """Check the conditions at actual effective times only after the inference step."""
    frames = clip['optical']
    times = np.asarray([f['t'] for f in frames])
    pos = fleet.at(times)[clip['actor']][:,:3]
    sight = pos-np.asarray(clip['eye'])
    sight /= np.linalg.norm(sight,axis=1,keepdims=True)
    angles = np.full(len(times),np.inf)
    for j in np.unique(w.index[w.valid]):
        for o,tag in zip(frames[j]['observations'],clip['targets'][j],strict=True):
            if tag==clip['actor']:
                u = np.asarray(o['ray_enu'])
                angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(u,sight[j])),u@sight[j]))
                angles[j] = min(angles[j],angle)
    lag = abs(w.relative[None]-dt[:,None,None])
    distance = np.linalg.norm(origin[:,:,None]-pos[w.index],axis=-1)
    motion = distance<=model.SPEED*lag+TOL
    angular = angles[w.index]<=model.ANGLE
    valid = motion&angular&w.valid
    at_nearest = np.argmin(lag,axis=2)[...,None]
    eligible = w.valid.sum(axis=1)>=model.MINIMUM
    out = {}
    clock = abs(dt[:,None])<=model.CLOCK
    for k in model.METHODS:
        if k=='single':
            allowed = model.SPEED*(times[w.first]-w.stamps+model.CLOCK)
            gap = np.linalg.norm(origin-pos[w.first],axis=2)
            ok = (gap<=allowed+TOL)&(angles[w.first]<=model.ANGLE)&w.early
        elif k=='nearest':
            ok = np.take_along_axis(valid,at_nearest,axis=2)[...,0]&eligible
        else:
            ok = ((w.valid&~valid).sum(axis=2)<=model.TRIM[k])&eligible
        out[k] = ok&clock
    return out


def summarize(w,times,first,low,valid,sensor,geometry,target,start,method):
    event = w.release if method!='single' else times[w.first]
    supported = model.triples(w.stamps,valid)
    rows = {}
    for i,c in enumerate(CASES):
        j = int(first[i])
        ready = np.isfinite(low[i])
        def take(h,n):
            if h<0 or not ready[h]:
                return None
            sub = slice(h+1-n,h+1)
            return dict(index=h,time=float(event[h]-start),lower=float(low[i,h]),
                        target=float(target[i,h]),sensor=bool(sensor[i,sub].all()),
                        geometry=bool(geometry[i,sub].all()),valid=bool(valid[i,sub].all()))
        rows[c] = dict(ready=int(ready.sum()),valid=int(valid[i].sum()),possible=bool(supported[i].any()),
                       first=take(j,3),fixed=take(FIXED,1))
    return rows


def evaluate(fleet,clip,spec):
    t,points,origin,dt,shift = inputs(fleet,clip,spec)
    w,estimates = model.infer(t,points,np.asarray(clip['eye']),clip['optical'])
    decisions = {(method,b):model.detect(t,value,b) for method,value in estimates.items() for b in model.NOISE}
    # The true path, injected error, target identity and actual effective time are for scoring only.
    geometry = assumptions(fleet,clip,w,origin,dt)
    target = np.linalg.norm(shift,axis=2)
    error = np.linalg.norm(points-origin-shift,axis=2)
    times = np.array([f['t'] for f in clip['optical']])
    start = times[0]+7.
    rows = {}
    for method in model.METHODS:
        rows[method] = {}
        for b in model.NOISE:
            low,first = decisions[method,b]
            sensor = error<=b
            valid = geometry[method]&sensor
            if np.any(valid&(~np.isfinite(low)|(low>target+TOL))):
                raise ValueError('conditional lower bound missed the spatial target')
            rows[method][str(b)] = summarize(w,times,first,low,valid,sensor,geometry[method],target,start,method)
    return rows


def validate(spec,rows):
    if set(rows)!=set(model.METHODS):
        raise ValueError('unknown comparison')
    for method,arms in rows.items():
        if set(arms)!=set(map(str,model.NOISE)):
            raise ValueError('incomplete allowances')
        earlier = None
        for b in model.NOISE:
            panel = arms[str(b)]
            if set(panel)!=set(CASES):
                raise ValueError('missing case')
            for c,r in panel.items():
                if (not 0<=r['valid']<=r['ready']<=44 or type(r['possible'])!=bool
                        or r['ready']!=arms['12']['noisy']['ready'] or r['possible'] and r['valid']<3):
                    raise ValueError('invalid support')
                for key in ('first','fixed'):
                    a = r[key]
                    if a is None:
                        continue
                    if (not 0<=a['index']<44 or not 0.<=a['time']<9.
                            or not 0.<=a['lower']<1.e5 or not 0.<=a['target']<=501.
                            or c in ('noisy','delay','ahead') and a['target']>TOL
                            or any(type(a[k])!=bool for k in ('sensor','geometry','valid'))
                            or a['valid']!=(a['geometry'] and a['sensor'])
                            or a['valid'] and a['lower']>a['target']+TOL
                            or key=='fixed' and a['index']!=FIXED
                            or key=='first' and (a['index']<2 or a['lower']<=0 or a['valid'] and not r['possible'])):
                        raise ValueError('invalid window result')
                if earlier is not None:
                    y = earlier[c]
                    old,new = y['fixed'],r['fixed']
                    if (r['valid']<y['valid'] or y['possible'] and not r['possible']
                            or r['first'] and (not y['first'] or r['first']['index']<y['first']['index'])
                            or (new is None)!=(old is None)
                            or new and abs(new['lower']-max(0.,old['lower']-6.))>TOL):
                        raise ValueError('inconsistent noise tolerance')
            earlier = panel


def run(source,folder,until):
    plan,jobs = design(source)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,jobs,
        lambda s:evaluate(fleet,verified_clip(source,s['clip']),s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.folder,a.until)
