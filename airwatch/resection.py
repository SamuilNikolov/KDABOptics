"""Local camera resection from matched stationary points with an unseen check set."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from optics import Lens,lens_from_record
from .landmarks import FIELDS,load_points


@dataclass(frozen=True)
class Solution:
    lens: Lens | None
    status: str
    inliers: int
    check_rmse: float | None
    check_max: float | None


def read_survey(rows):
    labels=[r['id'].strip() for r in rows]
    if (not all(labels) or len(set(labels))!=len(rows)
            or any(r['split'] not in ('fit','check') for r in rows)):
        raise ValueError('invalid landmark IDs or split')
    numbers=np.array([[r[k] for k in FIELDS[2:]] for r in rows],float)
    if numbers.ndim!=2:
        raise ValueError('empty survey')
    return numbers[:,:3],numbers[:,3:],np.array([r['split']=='fit' for r in rows])


def calibration(lens):
    """Serialize a cropped rectilinear result using the existing field format."""
    w,h=lens.w,lens.h
    c=dict(enu=lens.eye.tolist(),height=h,projection=1,fit=1,
           fov=float(np.rad2deg(2.*np.arctan(w/(2.*lens.f)))),f_px=float(lens.f),
           cx=float(lens.center[0]),cy=float(lens.center[1]+(w-h)/2.),k=[0.]*4,
           **dict(zip(('forward','right','up'),lens.R.tolist())))
    return dict(edge=w,cameras={'cam0':c})


def solve(initial,xyz,uv,fit,*,move=False,image_matches=False):
    """Refine pointing, roll, focal length and optionally ENU position.

    Requires an approximate rectified pinhole camera. The principal point
    and aspect ratio stay fixed. The check set can veto, never tune, the fit.
    """
    xyz,uv,fit=np.asarray(xyz,float),np.asarray(uv,float),np.asarray(fit)
    size=np.array([initial.w,initial.h])
    if (initial.model!=1 or initial.spec.get('fit')!=1 or initial.h!=initial.active
            or not 0.<initial.f<1.e7 or np.any(size<=0) or initial.h>initial.w
            or np.shape(initial.R)!=(3,3) or not np.allclose(initial.R@initial.R.T,np.eye(3),atol=1.e-5)
            or np.linalg.det(initial.R)>0. or np.shape(initial.eye)!=(3,)
            or not np.isfinite(initial.eye).all() or not np.isfinite(initial.center).all()):
        raise ValueError('expected cropped rectilinear camera in the ENU basis')
    if (xyz.ndim!=2 or xyz.shape[1]!=3 or uv.shape!=(len(xyz),2)
            or fit.shape!=(len(xyz),) or fit.dtype.kind!='b'
            or not np.isfinite(xyz).all() or not np.isfinite(uv).all()
            or (uv<-.5).any() or (uv>=size-.5).any()
            or any(len(np.unique(x,axis=0))!=len(x) for x in (xyz,uv))):
        raise ValueError('expected distinct in-frame survey points and boolean fit mask')
    if image_matches and move:
        raise ValueError('direction matches require a fixed camera center')
    if fit.sum()<8 or (~fit).sum()<(12 if image_matches else 4):
        return Solution(None,'sparse',0,None,None)
    def spread(p):
        d=np.linalg.svd((p-p.mean(axis=0))/size,compute_uv=False)/np.sqrt(len(p))
        return d[0]>=.12 and d[1]>=.035
    if not spread(uv[fit]):
        return Solution(None,'cluster',0,None,None)
    depth=((xyz[fit]-initial.eye)@initial.R.T)[:,0]
    if np.any(depth<=1.):
        return Solution(None,'behind',0,None,None)
    if move and np.std(1./depth)<.12*np.mean(1./depth):
        return Solution(None,'depth',0,None,None)
    bounds=np.array([.09]*3+[.25]+([20.]*3 if move else []))
    def camera(x):
        basis=Rotation.from_rotvec(x[:3]).as_matrix()@initial.R
        eye=initial.eye+x[4:] if move else initial.eye.copy()
        return basis,eye,initial.f*np.exp(x[3])
    def residual(x,mask):
        basis,eye,focal=camera(x)
        local=(xyz[mask]-eye)@basis.T
        projected=initial.center+local[:,1:]*[focal,-focal]/np.maximum(local[:,:1],1.e-6)
        return (projected-uv[mask]).ravel()
    def optimize(mask,x):
        return least_squares(residual,x,args=(mask,),loss='soft_l1',f_scale=.75,
                             bounds=(-bounds,bounds),x_scale='jac',max_nfev=80)
    first=optimize(fit,np.zeros_like(bounds))
    keep=fit.copy()
    keep[fit]=np.linalg.norm(residual(first.x,fit).reshape(-1,2),axis=1)<=2.5
    n=int(keep.sum())
    if not first.success or n<max(8,.65*fit.sum()) or not spread(uv[keep]):
        return Solution(None,'consensus',n,None,None)
    final=optimize(keep,first.x)
    if not final.success or np.any(abs(final.x)>=.999*bounds):
        return Solution(None,'limit',n,None,None)
    basis,eye,focal=camera(final.x)
    result=Lens(None,dict(initial.spec,focal_px=float(focal),
                          fov=float(np.rad2deg(2.*np.arctan(initial.w/(2.*focal))))))
    result.R,result.eye=basis,eye
    check,inside=result.project(xyz[~fit])
    if not image_matches and not inside.all():
        return Solution(None,'outside',n,None,None)
    error=np.linalg.norm(check-uv[~fit],axis=1)
    rms,worst=float(np.sqrt(np.mean(error**2))),float(error.max())
    if image_matches:
        # Unfiltered held-out descriptors can include false matches. Require
        # at least 75% agreement across the image and preserve the full RMS.
        good=inside&(error<=2.)
        accepted=(good.sum()>=max(10,.75*len(good)) and spread(uv[~fit][good])
                  and np.median(np.where(inside,error,np.inf))<=1.)
    else:
        accepted=rms<=1.5 and worst<=3. and spread(uv[~fit])
    if not accepted:
        return Solution(None,'check',n,rms,worst)
    return Solution(result,'accepted',n,rms,worst)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('initial',type=Path,help='Approximate field.json')
    p.add_argument('survey',type=Path,help='Stationary landmark CSV')
    p.add_argument('output',type=Path)
    p.add_argument('--move',action='store_true',help='Also solve for camera center')
    a=p.parse_args()
    initial=lens_from_record(json.loads(a.initial.read_text()),0,True)
    answer=solve(initial,*read_survey(load_points(a.survey)),move=a.move)
    print(json.dumps(dict(status=answer.status,inliers=answer.inliers,
                          check_rmse=answer.check_rmse,check_max=answer.check_max),allow_nan=False))
    if answer.lens is None:
        raise SystemExit(2)
    with a.output.open('x') as target:
        json.dump(calibration(answer.lens),target,indent=2,allow_nan=False)


if __name__=='__main__':
    main()
