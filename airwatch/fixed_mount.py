"""Validate a proposed calibration with control pixels and an independent camera center."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .landmarks import load_points
from .resection import calibration,read_survey
from .survey_gate import verify


@dataclass(frozen=True)
class MountCheck:
    action: str
    status: str
    upper_m: float | None


def center_bound(eye,observed,radius):
    """Maximum optical-center discrepancy given an external Euclidean error bound."""
    a,b=np.asarray(eye,float),np.asarray(observed,float)
    if (a.shape!=(3,) or b.shape!=(3,) or not np.isfinite([a,b]).all()
            or not isinstance(radius,(int,float)) or isinstance(radius,bool)
            or not np.isfinite(radius) or radius<0.):
        raise ValueError('need two finite ENU positions and an external error radius')
    return float(np.linalg.norm(a-b)+radius)


def check(lens,controls,mount,allowance):
    """Withhold when the survey is missing, the location is uncertain or points disagree."""
    if not isinstance(allowance,(int,float)) or isinstance(allowance,bool) or not 0.<allowance<np.inf:
        raise ValueError('invalid center allowance')
    if lens is None:
        return MountCheck('withhold','unregistered',None)
    if not isinstance(mount,dict) or 'enu' not in mount or 'radius_m' not in mount:
        return MountCheck('withhold','unsurveyed',None)
    limit=center_bound(lens.eye,mount['enu'],mount['radius_m'])
    if limit>allowance:
        return MountCheck('withhold','position',limit)
    result=verify(lens,*controls)
    return MountCheck('accept' if result.ok else 'withhold',result.status,limit)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('candidate','controls','mount','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--allowance-m',type=float,required=True)
    a=p.parse_args()
    lens=lens_from_record(json.loads(a.candidate.read_text()),0,True)
    xyz,uv,fit=read_survey(load_points(a.controls))
    if fit.any():
        p.error('all independent marks must use split=check')
    result=check(lens,(xyz,uv),json.loads(a.mount.read_text()),a.allowance_m)
    print(json.dumps(vars(result),allow_nan=False))
    if result.action!='accept':
        raise SystemExit(2)
    with a.output.open('x') as file:
        json.dump(calibration(lens),file,allow_nan=False,indent=2)


if __name__=='__main__':
    main()
