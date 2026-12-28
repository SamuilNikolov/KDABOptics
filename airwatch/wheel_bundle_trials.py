"""Matched synthetic validation for the three-wheel optical sequence fit."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .gear_trials import camera
from .wheel_bundle import fit, MODES

CASES=('steady','zoom','varying_yaw','offset','mixed')


def experiment(n=128,seed=260367):
    if n<1:
        raise ValueError('need at least one pass')
    rng=np.random.default_rng(seed)
    t=np.arange(-10.,11.)
    results={(case,method):[] for case in CASES for method in MODES}
    for _ in range(n):
        speed=rng.uniform(60.,75.)
        center=rng.uniform(1500.,1800.)
        x=center-speed*t
        z=(x+rng.uniform(100.,300.))*np.tan(np.deg2rad(rng.uniform(2.5,3.5)))-rng.uniform(2.,12.)
        yaw=rng.uniform(-1.,1.)
        drift=rng.uniform(-.5,.5)
        nominal=rng.uniform(24000.,32000.)
        zoom=rng.uniform(-.05,.05)
        d=rng.uniform(180.,320.)
        error=rng.uniform(-10.,10.)
        noise=rng.normal(size=(3,len(t)))
        for case in CASES:
            theta=yaw+(drift*t/10 if case in ('varying_yaw','mixed') else 0.)
            focal=nominal*(1.+zoom*t/10) if case!='steady' else np.full(t.shape,nominal)
            offset=d+(error if case in ('offset','mixed') else 0.)
            u=camera(x,d,z,np.deg2rad(theta),focal)+noise
            for method in MODES:
                try:
                    result=fit(t,u,offset,focal if method=='logged' else nominal,method)
                except ValueError:
                    continue
                results[case,method].append((result.boundary,result.rms_px,
                    abs(result.range_at(0.)-center),abs(result.speed_mps-speed)*3600/1852.,
                    abs(result.aspect_deg-yaw)))
    for (case,method),samples in results.items():
        if not samples:
            raise ValueError('empty cell')
        values=np.asarray(samples)
        row=dict(case=case,method=method,seed=seed,scheduled=n,solved=len(samples),
                 boundary=int(values[:,0].sum()),within10=int((values[:,2]<=10.).sum()))
        for key,column in zip(('fit_px','range_m','speed_kt','aspect_deg'),values.T[1:]):
            row['median_'+key],row['p95_'+key]=np.round(np.percentile(column,[50,95]),3)
        yield row


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    args=p.parse_args()
    rows=list(experiment())
    with args.csv.open('x',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
