"""Fit a 2D similarity to static texture after a coarse centered scale estimate."""
from dataclasses import dataclass

import cv2
import numpy as np

from .center_scale import CenterScale,matrix


@dataclass(frozen=True)
class Result:
    transform: np.ndarray | None
    reason: str
    coarse: float | None
    tracks: int
    fit: int
    checked: int
    within: int


def least_squares(src,dst):
    """Equal-weight rotation and uniform scale with translation in pixels."""
    x=src-src.mean(0)
    y=dst-dst.mean(0)
    n=np.sum(x*x)
    if n<=0.:
        raise ValueError('coincident points')
    c=np.sum(x*y)/n
    s=np.sum(x[:,0]*y[:,1]-x[:,1]*y[:,0])/n
    rot=np.array([[c,-s],[s,c]])
    shift=dst.mean(0)-rot@src.mean(0)
    return np.vstack([np.column_stack((rot,shift)),[0.,0.,1.]])


def residual(h,x,y):
    return np.linalg.norm(x@h[:2,:2].T+h[:2,2]-y,axis=1)


class Similarity:
    def __init__(self,ref,center):
        self.zoom=CenterScale(ref,center)
        self.ref=ref.copy()
        h,w=ref.shape
        mask=np.zeros_like(ref)
        mask[round(.16*h):round(.84*h),round(.16*w):round(.84*w)]=255
        found=cv2.goodFeaturesToTrack(ref,180,.001,12,mask=mask,blockSize=5)
        self.xy=found.reshape(-1,2) if found is not None else np.empty((0,2),np.float32)
        # Hold out every third point in reference quality order before tracking.
        self.check=np.arange(len(self.xy))%3==2

    def estimate(self,image):
        if image.dtype!=np.uint8 or image.shape!=self.ref.shape:
            raise ValueError('image mismatch')
        if self.zoom.n<6 or len(self.xy)<24:
            return Result(None,'texture',None,0,0,0,0)
        coarse=self.zoom.scores(image,self.zoom.coarse)
        idx=int(np.argmax(np.maximum(coarse,0.).mean(1)))
        if idx in (0,len(self.zoom.grid)-1):
            return Result(None,'boundary',None,0,0,0,0)
        z=float(self.zoom.grid[idx])
        h=matrix(self.zoom.center,z)
        restored=cv2.warpAffine(image,h[:2],image.shape[::-1],flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
        settings=dict(winSize=(17,17),maxLevel=2,
                      criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,20,.02))
        xy=self.xy
        uv,a,_=cv2.calcOpticalFlowPyrLK(self.ref,restored,xy,None,**settings)
        back,b,_=cv2.calcOpticalFlowPyrLK(restored,self.ref,uv,None,**settings)
        valid=(a.ravel()!=0)&(b.ravel()!=0)&(np.linalg.norm(xy-back,axis=1)<.7)
        valid&=(np.linalg.norm(uv-xy,axis=1)<36.)
        train=valid&~self.check
        test=valid&self.check
        n=int(valid.sum())
        m=int(test.sum())
        if train.sum()<12 or m<6:
            return Result(None,'sparse',z,n,0,m,0)
        _,mask=cv2.estimateAffinePartial2D(xy[train],uv[train],method=cv2.RANSAC,
            ransacReprojThreshold=.85,maxIters=300,confidence=.999)
        if mask is None:
            return Result(None,'fit',z,n,0,m,0)
        keep=np.flatnonzero(train)[mask.ravel()!=0]
        count=len(keep)
        if count<max(10,.65*train.sum()) or np.ptp(xy[keep,0])<self.ref.shape[1]*.20:
            return Result(None,'spread',z,n,count,m,0)
        refine=least_squares(xy[keep].astype(float),uv[keep].astype(float))
        ok=int((residual(refine,xy[test],uv[test])<=1.).sum())
        if ok<max(5,.75*m):
            return Result(None,'validation',z,n,count,m,ok)
        return Result(h@refine,'ok',z,n,count,m,ok)
