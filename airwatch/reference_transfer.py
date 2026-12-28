"""Transfer a fixed-center calibration using static regions of two rectified images."""
from dataclasses import dataclass

import cv2
import numpy as np

from optics import Lens
from .resection import Solution,solve


@dataclass(frozen=True)
class Features:
    size: tuple
    xy: np.ndarray
    descriptors: np.ndarray


def extract(image,*,exclude=(.39,.68)):
    """Exclude the motion corridor and border. Coordinates are in the input image."""
    if image.dtype!=np.uint8 or image.ndim!=2 or min(image.shape)<64:
        raise ValueError('expected a grayscale image')
    top,bottom=exclude
    if not 0.<=top<bottom<=1.:
        raise ValueError('invalid mask band')
    h,w=image.shape
    gray=cv2.createCLAHE(clipLimit=4.,tileGridSize=(12,8)).apply(image)
    sift=cv2.SIFT_create(contrastThreshold=.009,edgeThreshold=15)
    keys,desc=sift.detectAndCompute(gray,None)
    if desc is None:
        return Features((w,h),np.empty((0,2)),np.empty((0,128),np.float32))
    p=np.array([k.pt for k in keys])
    scale=np.array([k.size for k in keys])
    use=((p[:,1]<top*h-2.*scale)|(p[:,1]>bottom*h+2.*scale))
    use&=(scale<20.)&(p[:,0]>16)&(p[:,0]<w-16)&(p[:,1]>16)&(p[:,1]<h-16)
    # One descriptor per small cell keeps repeated textures from dominating.
    keep=np.flatnonzero(use)
    _,idx=np.unique(np.floor(p[keep]/8.),axis=0,return_index=True)
    use=keep[idx]
    return Features((w,h),p[use],desc[use])


def link(a,b):
    """Mutual ratio test, then deterministic spatial holdout on the reference."""
    if min(len(a.xy),len(b.xy))<2:
        return np.empty((0,2)),np.empty((0,2)),np.zeros(0,bool)
    matcher=cv2.BFMatcher()
    def pairs(src,dst):
        return {(r.queryIdx,r.trainIdx) for r,s in matcher.knnMatch(src,dst,k=2)
                if r.distance<.79*s.distance}
    hits=sorted(pairs(a.descriptors,b.descriptors)&
                {(j,i) for i,j in pairs(b.descriptors,a.descriptors)})
    ij=np.array(hits,int).reshape(-1,2)
    src,dst=a.xy[ij[:,0]],b.xy[ij[:,1]]
    cells=np.floor(src/np.array(a.size)*[18.,12.]).astype(int)
    fit=(cells[:,0]+2*cells[:,1])%3!=0
    return src,dst,fit


def resized(lens,size):
    w,h=size
    if w*h<=0 or w*lens.h!=h*lens.w:
        raise ValueError('only uniform rescaling is supported')
    scale=w/lens.w
    center=(lens.center+.5)*scale-.5
    camera=Lens(None,dict(lens.spec,size=[w,h],active_height=h,
                          principal_px=center.tolist(),focal_px=lens.f*scale))
    camera.R,camera.eye=lens.R.copy(),lens.eye.copy()
    return camera


def transfer(reference,first,second):
    """Return a vetoed or accepted solve and the raw holdout correspondences."""
    if first.size!=(reference.w,reference.h):
        raise ValueError('reference size mismatch')
    initial=resized(reference,second.size)
    src,dst,fit=link(first,second)
    rays,ok=reference.rays(src)
    if not ok.all():
        raise ValueError('invalid reference aperture')
    # Directions suffice for rotation and focal length with a common center.
    xyz=reference.eye+1000.*rays
    check=xyz[~fit],dst[~fit]
    if fit.sum()<12 or (~fit).sum()<12:
        return Solution(None,'sparse',0,None,None),check
    # Discard gross mismatches within training only, leaving checks untouched.
    _,mask=cv2.estimateAffinePartial2D(src[fit],dst[fit],method=cv2.RANSAC,
                                      ransacReprojThreshold=3.,maxIters=1000)
    if mask is None:
        return Solution(None,'similarity',0,None,None),check
    use=~fit
    use[fit]=mask.ravel().astype(bool)
    return solve(initial,xyz[use],dst[use],fit[use],image_matches=True),check
