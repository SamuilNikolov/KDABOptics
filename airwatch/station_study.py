"""Baseline design only. One recorded optical ray and one simulated second station."""
import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .displacement_study import perturbations,acquire
from .geometry import unit,triangulate,fit
from .integrity_study import aligned,percentile,axes
from .recordings import read
from .reserve_protocol import digest,write_once
from .score import table

BASELINES = (.24,25.,100.,250.,500.)
ANGLES = (0.,30.,90.)
CLOCKS = (0.,.10)


def second_ray(point,eye,noise):
    frame = axes(point,eye)
    return unit(frame['radial']+noise[0]*frame['right']+noise[1]*frame['up'])


def compare(eyes,rays,reported):
    """Only pass reports after the simultaneous optical solution is complete."""
    point = triangulate(eyes,rays,.025)
    if point is None:
        return None
    if any(np.dot(point-eye,ray)<=0 for eye,ray in zip(eyes,rays)):
        return None
    return dict(optical=point,discrepancy=reported-point)


def evaluate(data,seed):
    base = aligned(data)
    key = data['target']
    track = acquire(data,base).get(key)
    eye = np.array(data['eye'])
    shots = data['samples']
    pos = np.stack([p[key]['enu'] for p in base])
    times = np.array([s['t'] for s in shots])
    forward = unit((pos[30]-eye)*[1.,1.,0.])
    right = np.cross(forward,[0.,0.,1.])
    rng = np.random.default_rng(seed)
    jitter = np.radians(rng.normal(0,.02,(len(pos),2))+rng.normal(0,.015,(1,2)))
    error = perturbations(seed+500,len(pos),'correlated3')[0]
    for length,angle,lag in product(BASELINES,ANGLES,CLOCKS):
        a = np.radians(angle)
        other = eye+length*(np.cos(a)*forward+np.sin(a)*right)
        history = []
        for i in range(30,70):
            stamp = times[i]
            obs = next((o for o in shots[i]['observations'] if o['track']==track),None)
            row = dict(baseline_m=length,direction_deg=angle,lag_s=lag,frame=i,range_m=np.linalg.norm(pos[i]-eye))
            if obs is not None:
                second = pos[i]+(pos[i-1]-pos[i])*lag/(times[i]-times[i-1])
                rays = [np.asarray(obs['ray_enu']),second_ray(second,other,jitter[i])]
                axis = unit(pos[i]-eye)
                injected = axis*150.
                estimate = compare([eye,other],rays,pos[i]+error[i]+injected)
                if estimate is not None:
                    p = estimate['optical']
                    delta = estimate['discrepancy']
                    row.update(optical_error_m=np.linalg.norm(p-pos[i]),
                               discrepancy_error_m=np.linalg.norm(delta-injected),
                               up_error_m=abs(delta[2]),radial_error_m=abs(delta@axis-150.))
                    history = [v for v in history if stamp-v[0]<=2.01]
                    if history and stamp-history[-1][0]>.45:
                        history.clear()
                    history.append((stamp,p))
                    if len(history)>=8 and stamp-history[0][0]>=1.5:
                        _,speed = fit(np.array([v[0] for v in history]),np.array([v[1] for v in history]))
                        row['speed_error_mps'] = abs(np.linalg.norm(speed[:2])-base[i][key]['ground_speed_mps'])
            yield row


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        band = 'under1500' if r['range_m']<1500 else '1500to2300' if r['range_m']<2300 else '2300plus'
        for scope in ('all',band):
            groups[r['baseline_m'],r['direction_deg'],r['lag_s'],scope].append(r)
    for (length,angle,lag,scope),g in sorted(groups.items()):
        result = dict(baseline_m=length,direction_deg=angle,lag_s=lag,scope=scope,opportunities=len(g))
        for key in ('optical_error_m','discrepancy_error_m','radial_error_m','up_error_m','speed_error_mps'):
            v = [r[key] for r in g if key in r]
            result[key+'_n'] = len(v)
            result[key+'_median'] = percentile(v,50)
            result[key+'_p95'] = percentile(v,95)
        yield result


def run(folder,out):
    if out.exists():
        raise FileExistsError(out)
    rows = []
    for j,(name,h) in enumerate(sorted(read(folder/'manifest.json')['clips'].items())):
        if digest(folder/name)!=h:
            raise ValueError('changed input')
        rows.extend(evaluate(read(folder/name),19017+j))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'stations'
        dest.mkdir()
        path = dest/'stations.csv'
        table(path,list(summarize(rows)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(inputs=digest(folder/'manifest.json'),
                   code={n:digest(Path(__file__).with_name(n+'.py')) for n in
                         ('station_study','geometry','displacement_study','integrity_study')},
                   lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    run(a.data,a.out)
