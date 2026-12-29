"""Refine apparent engine spacing near two existing image peaks using grayscale only."""
from math import hypot
import cv2
import numpy as np

STEPS=80.
AXIS=np.arange(-19,20,dtype=np.float32)
DX,DY=np.meshgrid(AXIS,AXIS)
R2=DX*DX+DY*DY
SEARCH=R2<=8.**2
WEIGHT=np.exp(-.5*R2/5.**2)*SEARCH
MODES=('original','centroid','axial','ring','half_ring')


def shift(gray,x,y,spacing,mode):
    step=spacing/STEPS
    if min(x,y,gray.shape[1]-1.-x,gray.shape[0]-1.-y)<19.*step:
        return 0.,0.,'edge'
    patch=cv2.remap(gray,x+DX*step,y+DY*step,cv2.INTER_LINEAR).astype(np.float32)
    smooth=cv2.GaussianBlur(patch,(9,9),1.5)
    if mode=='centroid':
        floor=float(np.median(smooth[(R2>=100)&(R2<=196)]))
        signal=np.maximum(0.,floor-smooth)
    elif mode=='axial':
        neighbors=[np.roll(smooth,k,d) for k in (-9,9) for d in (0,1)]
        signal=np.maximum(0.,np.minimum.reduce(neighbors)-smooth)
    else:
        # Eight equally spaced comparisons. Ignore the two weakest neighbors
        # to permit edges of a dark wing passing through an engine.
        offsets=((0,9),(6,6),(9,0),(6,-6),(0,-9),(-6,-6),(-9,0),(-6,6))
        ring=np.stack([np.roll(smooth,k,(0,1)) for k in offsets])
        signal=np.maximum(0.,np.partition(ring,2,axis=0)[2]-smooth)
    confidence=float(signal[SEARCH].max())
    if confidence<5.:
        return 0.,0.,'flat'
    w=WEIGHT*np.maximum(0.,signal-.25*confidence)**2
    gain=step*(.5 if mode=='half_ring' else 1.)/float(w.sum())
    return float((w*DX).sum())*gain,float((w*DY).sum())*gain,'refined'


def refine(gray,xy,mode):
    if (mode not in MODES or gray.ndim!=2 or gray.dtype!=np.uint8
            or len(xy)!=4 or not np.isfinite(xy).all() or xy[0]>=xy[2]):
        raise ValueError('bad grayscale image or ordered pair')
    if mode=='original':
        return tuple(xy),('original','original')
    a,b,c,d=xy
    spacing=hypot(c-a,d-b)
    x,y,l=shift(gray,a,b,spacing,mode)
    u,v,r=shift(gray,c,d,spacing,mode)
    return (a+x,b+y,c+u,d+v),(l,r)


def scale_errors(xy,reference):
    def span(points):
        a,b,c,d=points
        if not np.isfinite(points).all() or a>=c:
            raise ValueError('invalid pair')
        return hypot(c-a,d-b)
    base=span(reference)
    size=span(xy)
    delta=np.asarray(xy).reshape(2,2)-np.asarray(reference).reshape(2,2)
    return (base,size,100.*(size/base-1.),100.*(base/size-1.),
            100.*float(np.linalg.norm(delta.mean(0)))/base,
            100.*float(np.linalg.norm(delta,axis=1).max())/base)
