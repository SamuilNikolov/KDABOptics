"""Recover along-runway station from the apparent spacing of the main wheels."""
import itertools

import numpy as np


def tire_centres(gray, box, threshold=85):
    """Return two dark wheel clusters near the detection base, or abstain.

    Pixel boxes are x0, y0, x1, y1. Intended for a head-on twin-main-gear
    pass with sky behind the tires. Reject ambiguous candidate pairs.
    Set threshold=None for the experimental local contrast rule.
    """
    if gray.ndim!=2:
        raise ValueError('provide a grayscale frame')
    x0,y0,x1,y1 = np.rint(box).astype(int)
    w = x1-x0
    if w < 50 or y1 <= y0 or y1-int(.08*w)<0 or x1<=0:
        return None
    top = y1-int(.08*w)
    roi = gray[top:y1+int(.06*w),max(0,x0):x1]
    if not roi.size:
        return None
    if threshold is None:
        if roi.dtype!=np.uint8:
            raise ValueError('local contrast requires 8-bit grayscale')
        hist = np.bincount(roi.ravel(),minlength=256).cumsum()
        low,sky = np.searchsorted(hist,np.array([.01,.65])*roi.size)
        if sky-low<20:
            return None
        threshold = .5*(low+sky)
    mask = roi<threshold
    bottom = np.where(mask.sum(1)>.022*w)[0]
    if not len(bottom):
        return None
    y = bottom[-1]
    xx = np.where(mask[max(0,y-int(.015*w)):y+1].mean(0)>.45)[0]
    if not len(xx):
        return None
    runs = np.split(xx,np.where(np.diff(xx)>.02*w)[0]+1)
    wheels = [(r[0]+r[-1])/2+max(0,x0) for r in runs
              if .022*w<=r[-1]-r[0]<=.067*w and len(r)>=.014*w]
    pairs = [(a,b) for a,b in itertools.combinations(wheels,2)
             if .165*w<b-a<.258*w]
    if len(pairs)==1:
        return (*pairs[0],y+top)
    return None


def far_station(span, track, focal_px, camera_offset, camera_station):
    """Far root only. Model assumes a level, uncrabbed aircraft on centreline.

    Width = f * track * x / (x**2 + offset**2), where x is distance
    until broadside. The width is not invertible through the broadside
    transition. The caller must independently restrict the flight phase.
    """
    span = np.asarray(span,dtype=float)
    focal_px = np.asarray(focal_px,dtype=float)
    if (np.any(span<=0) or not np.isfinite(span).all() or
        not np.isfinite([track,camera_offset,camera_station]).all()
        or not np.isfinite(focal_px).all() or np.any(focal_px<=0)
        or min(track,camera_offset)<=0):
        raise ValueError('invalid camera geometry or wheel spacing')
    k = focal_px*track/span
    if np.any(k<=2*camera_offset):
        raise ValueError('no unique far solution inside the requested branch')
    return camera_station-(k+np.sqrt(k*k-4*camera_offset**2))/2
