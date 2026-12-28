"""Withhold the final third of each wheel sequence from optical fitting."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .gear_trials import camera
from .wheel_bundle import fit, centered, project

METHODS=('yaw','drift','anchor','self','logged')
CASES=('steady','linear','stop','step','mixed')


def predict(train_t,train_px,test_t,offset,focal,reference,method):
    """Predict centered wheel coordinates without access to the test marks.

    All non-logged methods get a single later calibration. Only logged gets
    focal values for each exposure, including the forecast exposures.
    """
    t=np.asarray(train_t,float)
    q=np.asarray(test_t,float)
    if (method not in METHODS or q.ndim!=1 or not len(q) or not np.isfinite(q).all()
            or t.ndim!=1 or not len(t) or q[0]<=t[-1] or np.any(np.diff(q)<=0)):
        raise ValueError('need an ordered, disjoint forecast horizon')
    if method=='logged':
        f=np.asarray(focal,float)
        if f.shape!=(len(t)+len(q),) or np.any(f<=0.) or not np.isfinite(f).all():
            raise ValueError('incomplete lens log')
        model=fit(t,train_px,offset,f[:len(t)],'logged')
        scale=f[len(t):]
    else:
        if method=='anchor':
            if reference is None or reference<=q[-1]:
                raise ValueError('expected a later calibration epoch')
            model=fit(t,train_px,offset,focal,'drift',focal_time=reference)
        else:
            model=fit(t,train_px,offset,focal,method)
        a,b=model.focal_px[[0,-1]]
        scale=b+(b-a)*(q-t[-1])/(t[-1]-t[0])
    x=model.range_at(q)
    if np.any(x<=0.) or np.any(scale<=0.):
        raise ValueError('invalid forecast geometry')
    uv=np.stack(project(x,offset,7.59,12.64,model.aspect_deg))
    return model,centered(uv)*scale


def error_px(prediction,target):
    if prediction.shape!=target.shape or not np.isfinite(target).all():
        raise ValueError('invalid validation array')
    return float(np.sqrt(np.mean((prediction-centered(target))**2)))


def experiment(n=128,seed=260373):
    if n<=0:
        raise ValueError('empty trial')
    rng=np.random.default_rng(seed)
    t=np.arange(-10.,11.)
    ref=22.
    results={(case,method):[] for case in CASES for method in METHODS}
    for _ in range(n):
        speed=rng.uniform(60.,75.)
        x=rng.uniform(1500.,1800.)-speed*t
        z=(x+200.)*np.tan(np.deg2rad(rng.uniform(2.5,3.5)))-7.
        yaw=rng.uniform(-1.,1.)
        drift=rng.uniform(-.5,.5)
        nominal=rng.uniform(24000.,32000.)
        zoom=rng.uniform(-.05,.05)
        lateral=rng.uniform(180.,320.)
        err=rng.uniform(-10.,10.)
        noise=rng.normal(size=(3,len(t)))
        for case in CASES:
            # Time in seconds relative to the middle of the sequence.
            clock=np.r_[t,ref]
            if case=='steady':
                clock*=0.
            elif case=='stop':
                clock=np.minimum(clock,10.)
            elif case=='step':
                clock=10.*(clock>10.)
            f=nominal*(1.+zoom*clock/10.)
            angle=yaw+(drift*t/10. if case=='mixed' else 0.)
            d=lateral+(err if case=='mixed' else 0.)
            pixels=camera(x,lateral,z,np.deg2rad(angle),f[:-1])+noise
            for method in METHODS:
                try:
                    model,y=predict(t[:14],pixels[:,:14],t[14:],d,
                                    f[:-1] if method=='logged' else f[-1],ref,method)
                except ValueError:
                    continue
                results[case,method].append((model.boundary,model.rms_px,
                    error_px(y,pixels[:,14:]),abs(model.range_at(t[-1])-x[-1]),
                    abs(model.speed_mps-speed)*3600./1852.))
    for (case,method),samples in results.items():
        if not samples:
            raise ValueError('all fits failed')
        values=np.asarray(samples)
        row=dict(case=case,method=method,seed=seed,scheduled=n,solved=len(samples),
                 boundary=int(values[:,0].sum()),within10=int((values[:,3]<=10.).sum()))
        for key,column in zip(('fit_px','future_px','end_m','speed_kt'),values.T[1:],strict=True):
            row['median_'+key],row['p95_'+key]=np.round(np.percentile(column,[50,95]),3)
        yield row


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path)
    args=parser.parse_args()
    rows=list(experiment())
    with args.csv.open('x',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
