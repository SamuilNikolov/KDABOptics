"""Pinhole reprojection inside existing apertures. No extrapolation or aircraft-dependent pointing."""
import argparse
from copy import copy
from itertools import product

import cv2
import numpy as np

from optics import Lens,axes
from .geometry import direction
from .material_trials import AIRFRAMES,PASSES,COATS,setup,verify
from .recordings import Recording,evaluation_labels
from .score import table
from .sensor_delta import camera,validate_clock
from .track_audit import hull
from .weather_data import ROOT


# The 5 degree rectangle lies inside the overlap of all four source passes.
HEADING,PITCH,FIELD = 234.51,-.70,5.
WIDTH,HEIGHT = 960,540
MODES = ('resize','center','fixed')


def pinhole(width,height,hfov,eye,basis):
    if not 0<hfov<180 or min(width,height)<2:
        raise ValueError('invalid pinhole dimensions')
    spec = dict(size=[width,height],active_height=height,fov=hfov,
                principal_px=[(width-1)/2,(height-1)/2],projection=1,fit=1,k=[0]*4)
    lens = Lens(None,spec)
    lens.eye = np.array(eye,float)
    lens.R = np.array(basis,float)
    return lens


def matrix(lens):
    if (lens.model!=1 or lens.spec['fit']!=1 or lens.active!=lens.h or any(lens.k)
            or not np.isfinite(lens.f) or lens.f<=0 or not np.isfinite(lens.center).all()
            or not np.allclose(lens.R@lens.R.T,np.eye(3),rtol=0,atol=1e-6)
            or not np.isclose(np.linalg.det(lens.R),-1,rtol=0,atol=1e-6)):
        raise ValueError('expected calibrated horizontal-fit pinhole')
    cx,cy = lens.center
    return np.array([[cx,lens.f,0],[cy,0,-lens.f],[1,0,0]])@lens.R


def map_points(transform,points):
    x = np.column_stack((points,np.ones(len(points))))@transform.T
    if not np.isfinite(x).all() or np.any(x[:,2]<=0):
        raise ValueError('projected rays behind source')
    return x[:,:2]/x[:,2:]


def homography(source,target):
    if not np.allclose(source.eye,target.eye,rtol=0,atol=1.e-7):
        raise ValueError('optical centers differ')
    transform = matrix(source)@np.linalg.inv(matrix(target))
    # Positive depth over the rectangle makes each projected edge a finite
    # segment. The extreme x and y values must be attained at corners.
    extent = np.array([target.w-1,target.h-1])
    corners = np.array([[0,0],[1,0],[0,1],[1,1]])*extent
    pixels = map_points(transform,corners)
    if (pixels<0).any() or (pixels>[source.w-1,source.h-1]).any():
        raise ValueError('target extends beyond recorded pixels')
    # Bound the smallest local source-pixel scale over the entire image.
    # For each Jacobian entry, the numerator is affine and its denominator
    # is the squared homogeneous depth. The determinant scales as depth^-3.
    depths = corners@transform[2,:2]+transform[2,2]
    jac = (transform[:2,:2]-pixels[:,:,None]*transform[2,:2])/depths[:,None,None]
    numerator_max = np.max(np.abs(jac)*depths[:,None,None]**2,axis=0)
    max_scale = np.linalg.norm(numerator_max,ord=2)/depths.min()**2
    min_scale = abs(np.linalg.det(transform))/depths.max()**3/max_scale
    if min_scale<1-1.e-6:
        raise ValueError('would enlarge source detail')
    return transform,float(min_scale)


def virtual(rec,mode):
    if mode not in MODES:
        raise ValueError('unknown view')
    src = rec.lenses[0]
    camera(rec)
    if (src.w,src.h)!=(1920,1080) or len(rec.lenses)!=1:
        raise ValueError('expected one Full HD view')
    target = pinhole(WIDTH,HEIGHT,src.spec['fov'] if mode=='resize' else FIELD,
                     src.eye,axes(HEADING,PITCH) if mode=='fixed' else src.R)
    transform,bound = homography(src,target)
    alt = copy(rec)
    alt.lenses = {0:target}
    alt.windows = {0:(0,0,WIDTH,HEIGHT)}
    return alt,transform,bound


def sample(active,transform):
    if active.shape!=(1080,1920,3) or active.dtype!=np.uint8:
        raise ValueError('need the active aperture without the caption')
    return cv2.warpPerspective(active,transform,(WIDTH,HEIGHT),
                               flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)


def inventory():
    calibration = {}
    common_origin = None
    for actor,phase,coat in product(AIRFRAMES,PASSES,COATS):
        rec = Recording(verify(setup(actor,phase,coat,stepped=True,edge=1920)))
        validate_clock(rec.scene,rec.serials)
        if rec.fps!=30:
            raise ValueError('expected 30 Hz')
        if common_origin is None:
            common_origin = rec.lenses[0].eye
        if not np.allclose(rec.lenses[0].eye,common_origin,atol=1e-7,rtol=0):
            raise ValueError('recordings have different camera positions')
        key = actor,phase
        signature = np.r_[camera(rec),rec.scene]
        if not np.allclose(calibration.setdefault(key,signature),signature,rtol=0,atol=1.e-7):
            raise ValueError('camera or times changed between paint passes')
        yield actor,phase,coat,rec


def preview():
    for actor,phase,coat,rec in inventory():
        if coat!='stock':
            continue
        for mode in MODES:
            alt,transform,bound = virtual(rec,mode)
            lens = alt.lenses[0]
            truth = evaluation_labels(alt,hull=hull(actor))
            inside = truth['visible']
            az,el = direction(lens.R[0])
            yield dict(actor=actor,phase=phase,mode=mode,hfov=lens.spec['fov'],az=round(az,6),
                       elevation=round(el,6),min_scale_bound=round(bound,5),
                       inside=int(inside.sum()),partial=int((truth['partial'] & ~inside).sum()),
                       outside=int((~truth['partial']).sum()),
                       median_px=round(float(np.median(truth['size'][inside,0])),3) if inside.any() else None)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    a = p.parse_args()
    out = ROOT/a.name
    if not a.name.isidentifier() or out.exists():
        p.error('use a fresh local output name')
    results = list(preview())
    out.mkdir()
    table(out/'geometry.csv',results)
    for r in results:
        print(r['actor'],r['phase'],r['mode'],r['inside'],r['min_scale_bound'])
