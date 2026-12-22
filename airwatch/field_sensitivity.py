"""Offline camera timing and alignment sensitivity on saved Diamond bearings."""
import argparse

import numpy as np

from .decision_timeline import rows
from .geometry import unit
from .material_trials import AIRFRAMES,PASSES,setup,verify
from .recordings import Recording,evaluation_labels,read
from .score import table
from .sensor_delta import config,measure,validate_clock
from .weather_data import ROOT


# Each perturbation is independent. The simulated trajectory is never fitted to the observations.
CASES = [('reference',0)]+[(k,sign*v) for k,values in
         [('clock_ms',(25,50,100)),('yaw_deg',(.05,.1)),('east_m',(1,3)),
          ('north_m',(1,3)),('up_m',(1,3))] for v in values for sign in (-1,1)]


def residuals(times,positions,eye,rays):
    t,p,e,v = [np.asarray(a,dtype=float) for a in (times,positions,eye,rays)]
    n = len(t)
    if (t.shape!=(n,) or n<8 or p.shape!=(n,3) or v.shape!=p.shape or e.shape!=(3,) or
            not all(np.isfinite(a).all() for a in (t,p,e)) or
            not np.allclose(np.diff(t),1/30,atol=3e-8,rtol=0) or
            np.any(np.linalg.norm(p-e,axis=1)<10)):
        raise ValueError('expected a complete 30 Hz local trajectory and camera position')
    valid = np.isfinite(v).all(axis=1)
    if not np.isnan(v[~valid]).all() or not np.allclose(np.linalg.norm(v[valid],axis=1),1,atol=1e-5,rtol=0):
        raise ValueError('expected unit observations or all-NaN misses')
    # Remove the same endpoints in every arm so ±100 ms stays in the reference series.
    valid[:3] = False
    valid[-3:] = False
    if not valid.any():
        raise ValueError('no localized frames in the common time window')
    u = unit(v[valid])
    for key,amount in CASES:
        camera = e.copy()
        target = p[valid]
        visual = u
        if key=='clock_ms':
            query = t[valid]+amount/1000
            if query.min()<t[0]-3e-8 or query.max()>t[-1]+3e-8:
                raise ValueError('would require extrapolation')
            target = np.column_stack([np.interp(query,t,x) for x in p.T])
        elif key=='yaw_deg':
            a = np.deg2rad(amount)
            c,s = np.cos(a),np.sin(a)
            # Positive yaw increases azimuth clockwise from geographic north.
            visual = u@np.array([[c,-s,0],[s,c,0],[0,0,1]])
        elif key!='reference':
            camera[('east_m','north_m','up_m').index(key)] += amount
        direction = unit(target-camera)
        dot = (direction*visual).sum(axis=1)
        errors = np.degrees(np.arctan2(np.linalg.norm(np.cross(direction,visual),axis=1),dot))
        yield key,amount,valid.copy(),errors


def review(folder,actor,phase):
    spec,edge,normalized,_ = config(folder,actor,phase)
    if edge!=1920 or normalized:
        raise ValueError('expected native Full HD recordings')
    rec = Recording(verify(setup(actor,phase,'stock',spec['take'],True,edge)))
    validate_clock(rec.scene,rec.serials)
    eye = rec.lenses[0].eye
    frames = read(folder/f'{actor}_{phase}_stock.json')
    ticks = [r for r in rows(folder,'ticks.csv') if
             (r['actor'],r['phase'],r['coat'])==(actor,phase,'stock')]
    truth = evaluation_labels(rec)
    tracks = []
    baseline,decisions = measure(rec,frames,ticks,truth,matched_tracks=tracks)
    rays = np.full((len(frames),3),np.nan)
    for i,ident in enumerate(tracks):
        if ident is not None:
            obs, = [o for o in frames[i]['observations'] if o['track']==ident]
            if not np.allclose(obs['eye_enu'],eye,atol=1e-6,rtol=0):
                raise ValueError('observation origin differs from camera')
            rays[i] = obs['ray_enu']
    answers = np.array([bool(label) for _,_,label in decisions])
    for key,value,valid,error in residuals(rec.scene,truth['state'][:,:3],eye,rays):
        if key=='reference' and not np.allclose(error,baseline[valid],rtol=0,atol=2e-6):
            raise ValueError('saved angular residuals disagree')
        yield dict(run=folder.name,actor=actor,phase=phase,parameter=key,offset=value,
                   interior=len(valid)-6,matched=len(error),withheld=int((valid & ~answers).sum()),
                   missed=len(valid)-6-len(error),error_deg50=round(float(np.median(error)),6),
                   error_deg95=round(float(np.percentile(error,95)),6),
                   over_016deg=int((error>.16).sum()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--departure',default='SustainHD811')
    p.add_argument('--landing',default='SustainLand811')
    args = p.parse_args()
    out = ROOT/args.name
    if not all(v.isidentifier() for v in vars(args).values()) or out.exists():
        p.error('provide local experiment names and a fresh output name')
    reference = None
    result = []
    for phase in PASSES:
        folder = ROOT/getattr(args,phase)
        for actor in AIRFRAMES:
            cfg = config(folder,actor,phase)
            if reference is not None and reference!=cfg:
                raise ValueError('different settings across maneuvers')
            reference = cfg
            result.extend(review(folder,actor,phase))
            print(actor,phase,len(result),'rows',flush=True)
    out.mkdir(exist_ok=False)
    table(out/'residuals.csv',result)


if __name__=='__main__':
    main()
