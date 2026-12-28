"""Check a field camera against separate control marks before using its rays."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np

from optics import Lens,lens_from_record
from .landmarks import load_points
from .resection import calibration,read_survey,solve


@dataclass(frozen=True)
class Check:
    ok: bool
    status: str
    mean_px: float | None = None
    rms_px: float | None = None
    max_px: float | None = None


@dataclass(frozen=True)
class Decision:
    lens: Lens | None
    action: str
    before: Check
    after: Check | None


def verify(lens,xyz,uv):
    """Check the displacement vector mean as well as the individual residuals."""
    xyz,uv=np.asarray(xyz,float),np.asarray(uv,float)
    size=np.array([lens.w,lens.h])
    if (lens.model!=1 or lens.spec.get('fit')!=1 or lens.h!=lens.active
            or lens.h>lens.w or np.any(size<=0) or not 0.<lens.f<1.e7
            or not np.isfinite(lens.center).all() or not np.isfinite(lens.eye).all()
            or not np.allclose(lens.R@lens.R.T,np.eye(3),atol=1.e-5)
            or np.linalg.det(lens.R)>0.):
        raise ValueError('use a calibrated horizontal rectilinear camera')
    if (xyz.ndim!=2 or xyz.shape[1]!=3 or uv.shape!=(len(xyz),2)
            or not np.isfinite(xyz).all() or not np.isfinite(uv).all()
            or (uv<-.5).any() or (uv>=size-.5).any()
            or any(len(np.unique(x,axis=0))!=len(x) for x in (xyz,uv))):
        raise ValueError('expected distinct in-frame control marks')
    if len(xyz)<12:
        return Check(False,'sparse')
    d=np.linalg.svd((uv-uv.mean(0))/size,compute_uv=False)/np.sqrt(len(uv))
    if d[0]<.12 or d[1]<.035:
        return Check(False,'cluster')
    expected,visible=lens.project(xyz)
    if not visible.all():
        return Check(False,'outside')
    delta=expected-uv
    norms=np.linalg.norm(delta,axis=1)
    mean=float(np.linalg.norm(delta.mean(0)))
    rms=float(np.sqrt(np.mean(norms**2)))
    worst=float(norms.max())
    ok=mean<=.50 and rms<=1.50 and worst<=3.
    return Check(ok,'accepted' if ok else 'residual',mean,rms,worst)


def decide(initial,proposal,controls):
    """A separate set can veto both cameras but does not enter the solver."""
    first=verify(initial,*controls)
    if first.ok:
        return Decision(initial,'keep',first,None)
    if proposal is None:
        return Decision(None,'withhold',first,None)
    second=verify(proposal,*controls)
    if not second.ok:
        return Decision(None,'withhold',first,second)
    return Decision(proposal,'update',first,second)


def surveys(training,witness):
    if {r['id'].strip() for r in training}&{r['id'].strip() for r in witness}:
        raise ValueError('control IDs must be separate')
    fit=read_survey(training)
    xyz,uv,mask=read_survey(witness)
    if mask.any():
        raise ValueError('every control must have split=check')
    for main,check in zip(fit[:2],(xyz,uv)):
        if set(map(tuple,main))&set(map(tuple,check)):
            raise ValueError('repeated survey point')
    return fit,(xyz,uv)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('field','survey','controls','output'):
        p.add_argument(key,type=Path)
    a=p.parse_args()
    lens=lens_from_record(json.loads(a.field.read_text()),0,True)
    fit,witness=surveys(load_points(a.survey),load_points(a.controls))
    proposal=solve(lens,*fit,move=True)
    result=decide(lens,proposal.lens,witness)
    print(json.dumps(dict(action=result.action,proposal=proposal.status,
                          before=vars(result.before),after=vars(result.after) if result.after else None),
                     allow_nan=False))
    if result.lens is None:
        raise SystemExit(2)
    with a.output.open('x') as out:
        json.dump(calibration(result.lens),out,allow_nan=False,indent=2)


if __name__=='__main__':
    main()
