"""Fit a stationary rectified camera's pointing from surveyed local landmarks only."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record


FIELDS = ['id','split','east_m','north_m','up_m','x_px','y_px']


def load_points(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader = csv.DictReader(f,strict=True)
        if reader.fieldnames!=FIELDS:
            raise ValueError('expected '+','.join(FIELDS))
        rows = list(reader)
    if any(None in r or None in r.values() for r in rows):
        raise ValueError('incomplete landmark or extra field')
    return rows


def directions(vectors):
    d = np.linalg.norm(vectors,axis=1,keepdims=True)
    if not np.isfinite(d).all() or np.any(d<1e-9):
        raise ValueError('degenerate direction')
    return vectors/d


def solve(rows,eye,width,height,focal,principal=None):
    eye = np.asarray(eye,float)
    if principal is None:
        principal = ((width-1)/2,(height-1)/2)
    center = np.asarray(principal,float)
    if (eye.shape!=(3,) or center.shape!=(2,) or not np.isfinite(eye).all()
            or not np.isfinite(center).all() or not np.isfinite(focal) or focal<=0
            or type(width)!=int or type(height)!=int or not width>=height>0
            or (center<0).any() or (center>=[width,height]).any()):
        raise ValueError('invalid rectified camera')
    fov = float(np.degrees(2*np.arctan(width/(2*focal))))
    if fov>22:
        raise ValueError('detail reader supports a horizontal field of at most 22 degrees')
    names = [r['id'].strip() for r in rows]
    if len(names)!=len(set(names)) or not all(names):
        raise ValueError('expected distinct stationary landmark IDs')
    splits = [r['split'] for r in rows]
    if set(splits)!={'fit','check'} or splits.count('fit')<3:
        raise ValueError('use three or more fit landmarks and independent check landmarks')
    fit = np.array(splits)=='fit'
    data = np.array([[r[k] for k in FIELDS[2:]] for r in rows],float)
    xyz,uv = data[:,:3],data[:,3:]
    if (not np.isfinite(data).all() or (uv<-.5).any() or
            (uv>=np.array([width,height])-.5).any()):
        raise ValueError('invalid coordinates or observed point outside frame')
    if any(len(np.unique(points,axis=0))!=len(rows) for points in (xyz,uv)):
        raise ValueError('duplicate landmark position or measured pixel')
    if np.linalg.matrix_rank(uv[fit]-uv[fit].mean(axis=0))<2:
        raise ValueError('fit landmarks are collinear')
    world = directions(xyz-eye)
    local = directions(np.column_stack((np.full(len(rows),focal),uv[:,0]-center[0],center[1]-uv[:,1])))
    # The forward, right, up basis has negative determinant in east, north, up.
    # Only fit rows enter the least-squares alignment.
    u,s,vt = np.linalg.svd(local[fit].T@world[fit])
    if s[-1]<=s[0]*1e-12:
        raise ValueError('insufficient spread of surveyed fit directions')
    basis = u@np.diag([1.,1.,-np.sign(np.linalg.det(u@vt))])@vt
    cam = dict(enu=eye.tolist(),height=height,projection=1,fit=1,fov=fov,f_px=float(focal),
               cx=float(center[0]),cy=float(center[1]+(width-height)/2),k=[0,0,0,0],
               **dict(zip(('forward','right','up'),basis.tolist())))
    calibration = dict(edge=width,cameras={'cam0':cam})
    lens = lens_from_record(calibration,0,True)
    rays,usable = lens.rays(uv)
    if not usable.all():
        raise ValueError('observed point outside the calibrated lens aperture')
    predicted,visible = lens.project(xyz)
    angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(rays,world),axis=1),(rays*world).sum(1)))
    residual = predicted-uv
    errors = np.linalg.norm(residual,axis=1)
    report = {}
    for label,selection in [('fit',fit),('check',~fit)]:
        active = selection & visible
        report[label] = dict(points=int(selection.sum()),outside=int((selection & ~visible).sum()),
                             angle_deg_median=float(np.median(angles[selection])),
                             angle_deg_max=float(angles[selection].max()),
                             visible_rmse_px=float(np.sqrt(np.mean(errors[active]**2))) if active.any() else None)
    report['landmarks'] = [
        dict(id=name,split=splits[i],in_aperture=bool(visible[i]),angle_deg=float(angles[i]),
             predicted_minus_measured_px=residual[i].tolist() if visible[i] else None)
        for i,name in enumerate(names)]
    return calibration,report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('landmarks',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--eye',type=float,nargs=3,required=True,metavar=('E','N','U'))
    p.add_argument('--size',type=int,nargs=2,required=True,metavar=('WIDTH','HEIGHT'))
    p.add_argument('--focal-px',type=float,required=True)
    p.add_argument('--principal',type=float,nargs=2,metavar=('X','Y'))
    args = p.parse_args()
    calibration,report = solve(load_points(args.landmarks),args.eye,*args.size,args.focal_px,args.principal)
    args.output.mkdir(exist_ok=False)
    for filename,value in [('residuals.json',report),('field.json',calibration)]:
        (args.output/filename).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf8')
    print('Independent landmarks',report['check'])


if __name__=='__main__':
    main()
