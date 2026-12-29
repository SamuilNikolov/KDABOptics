"""One-parameter image registration for a calibrated, stationary pinhole camera."""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Fit:
    scale: float | None
    status: str
    tiles: int
    consistent: int
    score: float | None


def normalize(samples):
    x=samples.astype(np.float32)
    x-=x.mean(-1,keepdims=True)
    return x/np.maximum(1.,np.sqrt(np.sum(x*x,axis=-1,keepdims=True)))


def anchors(image,center):
    """One high-contrast patch per cell inside the common image footprint."""
    h,w=image.shape
    x,y=center
    # Prefer texture with radial structure. A tangential edge constrains scale.
    dx=cv2.Sobel(image,cv2.CV_32F,1,0)
    dy=cv2.Sobel(image,cv2.CV_32F,0,1)
    radial=dx*(np.arange(w,dtype=np.float32)-x)+dy*(np.arange(h,dtype=np.float32)[:,None]-y)
    energy=cv2.blur(np.abs(radial),(9,9))
    gx=np.linspace(.15*w,.85*w,9).astype(int)
    gy=np.linspace(.15*h,.85*h,7).astype(int)
    sy,sx=np.mgrid[-6:7:2,-6:7:2].reshape(2,-1)
    patches=[]
    for a,b in zip(gy,gy[1:]):
        for c,d in zip(gx,gx[1:]):
            _,_,_,(u,v)=cv2.minMaxLoc(energy[a:b,c:d])
            u+=c
            v+=a
            if np.hypot(u-x,v-y)<.11*w or image[v+sy,u+sx].std()<2.5:
                continue
            patches.append(np.stack((u+sx,v+sy),axis=-1))
    return np.array(patches,np.float32).reshape(-1,len(sx),2)


class CenterScale:
    """Search each image against a single calibrated reference, without a motion prior."""
    grid=np.arange(170,268,dtype=np.float32)/200.
    fine=np.arange(-25,26,dtype=np.float32)/5000.

    def __init__(self,gray,center):
        if gray.ndim!=2 or gray.dtype!=np.uint8 or min(gray.shape)<240:
            raise ValueError('need a full size grayscale reference')
        self.shape=gray.shape
        self.center=np.asarray(center,dtype=np.float32)
        if (self.center.shape!=(2,) or not np.isfinite(self.center).all() or
                np.max(np.abs(self.center-.5*np.array(gray.shape[::-1])))>2):
            raise ValueError('need a calibrated principal point near the sensor center')
        pts=anchors(gray,self.center)
        self.n=len(pts)
        if self.n>=6:
            x,y=pts.astype(int).transpose(2,0,1)
            self.ref=normalize(gray[y,x])
            self.offsets=(pts-self.center).reshape(1,-1,2)
            self.coarse=self.maps(self.grid)

    def maps(self,grid):
        xy=self.center+grid[:,None,None]*self.offsets
        return cv2.convertMaps(xy,None,cv2.CV_16SC2)

    def scores(self,gray,maps):
        x=cv2.remap(gray,*maps,cv2.INTER_LINEAR)
        patches=normalize(x.reshape(len(x),self.n,-1))
        return np.einsum('ijk,jk->ij',patches,self.ref)

    def measure(self,gray):
        if gray.shape!=self.shape or gray.dtype!=np.uint8:
            raise ValueError('image mismatch')
        if self.n<6:
            return Fit(None,'texture',self.n,0,None)
        scores=self.scores(gray,self.coarse)
        # Each cell contributes at most one vote. Do not reward negative correlations.
        j=int(np.argmax(np.maximum(scores,0.).mean(1)))
        if j in (0,len(self.grid)-1):
            return Fit(None,'boundary',self.n,0,None)
        grid=self.grid[j]+self.fine
        local=self.scores(gray,self.maps(grid))
        winners=np.argmax(scores,axis=0)
        good=(np.abs(winners-j)<=1)&(local.max(0)>.80)
        n=int(good.sum())
        if n<max(6,.40*self.n):
            return Fit(None,'consensus',self.n,n,None)
        quality=local[:,good].mean(1)
        k=int(np.argmax(quality))
        score=float(quality[k])
        if score<.80 or k in (0,len(grid)-1):
            return Fit(None,'weak',self.n,n,score)
        return Fit(float(grid[k]),'ok',self.n,n,score)


def matrix(center,scale):
    if not .85<scale<1.335:
        raise ValueError('invalid scale')
    x,y=center
    return np.array([[scale,0.,x*(1.-scale)],[0.,scale,y*(1.-scale)],[0.,0.,1.]])
