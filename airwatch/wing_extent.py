"""Measure tip-to-tip extent from two images, without colour or type scores.

Intended for near head-on, nearly level, light twins. Bounds on slopes,
visible half-length and contrast are experimental scene assumptions.
"""
import cv2
import numpy as np


def metric_crop(image,center,along_px,vertical_px):
    """Sample a 20 m by 4 m patch at 12 pixels per metre."""
    x,y=center
    scales=np.asarray([along_px,vertical_px])
    if not np.isfinite([x,y,*scales]).all() or min(scales)<4.:
        return None
    h,w=image.shape[:2]
    dx,dy=np.ceil(scales*[10,2]).astype(int)+2
    i,j=int(x)-dx,int(y)-dy
    if i<0 or j<0 or int(x)+dx>=w or int(y)+dy>=h:
        return None
    crop=image[j:j+2*dy+1,i:i+2*dx+1]
    mono=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY).astype(np.float32)
    matrix=np.array([[along_px/12,0,x-i-10*along_px],[0,vertical_px/12,y-j-2*vertical_px]])
    return cv2.warpAffine(mono,matrix,(241,49),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)


# Each row of the bank is a possible projected wing, from root toward tip.
# At a given half-span sample we allow a narrow vertical search.
X=np.arange(30,116)
Y=np.arange(13,40)[:,None,None]-np.linspace(.02,.12,6)[None,:,None]*(X-30)
Y=np.rint(Y).astype(int).reshape(-1,len(X))
DIST=np.arange(67,101)


def edge(contrast):
    """Find a wing using the inboard section, then search for its outer edge."""
    score=contrast[Y,X]
    core=score[:,:40]
    support=np.minimum(core,np.maximum(1.,np.median(core,axis=1,keepdims=True)*2.))
    line=int(support.mean(axis=1).argmax())
    v=score[line]
    peak=float(np.median(v[:40]))
    if peak<.65:
        return None
    # Compare contrast on both sides of each candidate endpoint.
    s=np.r_[0.,np.cumsum(np.minimum(v,peak*1.5))]
    j=DIST-30
    gain=(2*s[j]-s[j-8]-s[j+8])/8.
    key=int(gain.argmax())
    if gain[key]<.3*peak:
        return None
    return DIST[key]-.5


def width(patch):
    if patch is None:
        return np.nan
    if patch.shape!=(49,241):
        raise ValueError('expected calibrated patch')
    fast=cv2.GaussianBlur(patch,(3,3),.65)
    residual=np.abs(fast-cv2.GaussianBlur(fast,(1,11),2.8))
    contrast=cv2.dilate(residual,np.ones((5,1),np.uint8))
    left,right=edge(contrast[:,120::-1]),edge(contrast[:,120:])
    if left is None or right is None or abs(left-right)>14.:
        return np.nan
    return float((left+right)/12.)
