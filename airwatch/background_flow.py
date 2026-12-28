"""Alternative to treeline registration when fixed lower structures are visible."""
from dataclasses import dataclass

import cv2
import numpy as np

from .resection import solve,Solution


@dataclass(frozen=True)
class Template:
    gray: np.ndarray
    xy: np.ndarray
    xyz: np.ndarray
    train: np.ndarray


def normalize(img):
    """Local enhancement for rain, with the same treatment on both exposures."""
    if img.dtype!=np.uint8 or img.ndim!=2:
        raise ValueError('expected uint8 grayscale')
    return cv2.createCLAHE(clipLimit=3.,tileGridSize=(12,8)).apply(img)


def template(lens,image):
    gray=normalize(image)
    h,w=gray.shape
    if (w,h)!=(lens.w,lens.h):
        raise ValueError('template size mismatch')
    mask=np.zeros_like(gray)
    mask[round(.62*h):h-20,20:w-20]=255
    mask[20:round(.28*h),20:w-20]=255
    points=cv2.goodFeaturesToTrack(gray,maxCorners=240,qualityLevel=.003,minDistance=12.,
                                   mask=mask,blockSize=7)
    xy=points.reshape(-1,2) if points is not None else np.empty((0,2),np.float32)
    cells=np.floor(xy/[w,h]*[15,12]).astype(int)
    train=(cells[:,0]+2*cells[:,1])%3!=0
    rays,ok=lens.rays(xy)
    if not ok.all():
        raise ValueError('reference outside sensor')
    return Template(gray,xy,lens.eye+1000.*rays,train)


def transfer(lens,reference,image):
    """Match to a single calibrated keyframe. No frame-to-frame accumulation."""
    gray=normalize(image)
    if reference.gray.shape!=gray.shape:
        raise ValueError('flow requires matching frame sizes')
    xy=reference.xy
    if len(xy)<24:
        return Solution(None,'sparse',0,None,None)
    kw=dict(winSize=(21,21),maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,20,.02))
    uv,a,_=cv2.calcOpticalFlowPyrLK(reference.gray,gray,xy,None,**kw)
    rev,b,_=cv2.calcOpticalFlowPyrLK(gray,reference.gray,uv,None,**kw)
    good=(a.ravel()!=0)&(b.ravel()!=0)&(np.linalg.norm(xy-rev,axis=1)<=.75)
    good&=(uv>=10).all(1)&(uv<np.array(gray.shape[::-1])-10).all(1)
    ids=np.flatnonzero(good)
    if len(ids)<24:
        return Solution(None,'flow',0,None,None)
    _,which=np.unique(uv[ids],axis=0,return_index=True)
    ids=ids[which]
    train=reference.train[ids]
    if train.sum()<12 or (~train).sum()<12:
        return Solution(None,'sparse',0,None,None)
    used=ids[train]
    _,mask=cv2.estimateAffinePartial2D(xy[used],uv[used],method=cv2.RANSAC,
                                      ransacReprojThreshold=2.5,maxIters=1000)
    if mask is None:
        return Solution(None,'similarity',0,None,None)
    keep=~train
    keep[train]=mask.ravel().astype(bool)
    return solve(lens,reference.xyz[ids[keep]],uv[ids[keep]],train[keep],image_matches=True)
