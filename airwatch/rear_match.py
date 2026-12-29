"""Independent grayscale proposals for the two visible engine exits on receding jets."""
from dataclasses import dataclass
from math import hypot

import cv2
import numpy as np

# The reference frame supplies a single apparent engine spacing and a center.
D=24
X=18
Y=16
SHAPE=(25,37)
SPANS=tuple(round(float(x),4) for x in np.geomspace(22,185,17))
METHODS=('gray','edges','appearance','spots','combined')


@dataclass(frozen=True)
class Proposal:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float
    spacing: float

    def coords(self):
        return self.x1,self.y1,self.x2,self.y2


def gradient(x):
    return cv2.magnitude(cv2.Sobel(x,cv2.CV_32F,1,0),cv2.Sobel(x,cv2.CV_32F,0,1))


def prepare(image):
    if image.ndim!=2 or image.dtype!=np.uint8:
        raise ValueError('8-bit grayscale required')
    return cv2.GaussianBlur(image.astype(np.float32),(5,5),.7)


def template(gray,xy):
    l,y,r,v=xy
    if not np.isfinite(xy).all() or r-l<10.:
        raise ValueError('invalid seed')
    step=(r-l)/D
    yy,xx=np.indices(SHAPE,dtype=np.float32)
    u=(l+r)/2.+(xx-X)*step
    w=(y+v)/2.+(yy-Y)*step
    if min(u.min(),w.min())<0 or u.max()>=gray.shape[1]-1 or w.max()>=gray.shape[0]-1:
        raise ValueError('seed outside image')
    a=prepare(cv2.remap(cv2.GaussianBlur(gray,(0,0),max(.1,step*.4)),u,w,cv2.INTER_LINEAR))
    b=gradient(a)
    if min(a.std(),b.std())<1.e-5:
        raise ValueError('nearly constant template')
    return a,b


def dark_spots(gray):
    """Contrast of a dark disc with its local background, separately at both engines."""
    blurred=cv2.GaussianBlur(gray,(0,0),1.0)
    mean=cv2.GaussianBlur(gray,(0,0),3.6)
    variance=np.maximum(0.,cv2.GaussianBlur(gray*gray,(0,0),3.6)-mean*mean)
    score=(mean-blurred)/np.sqrt(variance+16.)
    return np.clip(score/1.6,0.,1.)


def maps(gray,ref):
    a=prepare(gray)
    light=cv2.matchTemplate(a,ref[0],cv2.TM_CCOEFF_NORMED)
    edge=cv2.matchTemplate(gradient(a),ref[1],cv2.TM_CCOEFF_NORMED)
    spots=dark_spots(a)
    h,w=light.shape
    def view(x,y):
        return spots[Y+y:Y+y+h,X+x:X+x+w]
    def pair(dy):
        l,r=view(-D//2,-dy),view(D//2,dy)
        return np.minimum(l,r)*.75+np.maximum(l,r)*.25
    pair_score=np.maximum.reduce([pair(-1),pair(0),pair(1)])
    score=.85*pair_score+.15*view(0,-1)
    appearance=(light+edge)*.5
    return light,edge,appearance,score,.5*score+.5*appearance


def propose(gray,ref,spans=SPANS):
    """Return one highest-scoring full-frame pair per rule, with no temporal or identity input."""
    if gray.ndim!=2 or gray.dtype!=np.uint8:
        raise ValueError('expected gray frame')
    best={m:None for m in METHODS}
    h,w=gray.shape
    for spacing in spans:
        if not np.isfinite(spacing) or not 8.<=spacing<=max(h,w):
            raise ValueError('invalid spacing')
        H,W=round(h*D/spacing),round(w*D/spacing)
        if H<SHAPE[0] or W<SHAPE[1]:
            continue
        a=cv2.resize(gray,(W,H),interpolation=cv2.INTER_AREA if W<=w else cv2.INTER_LINEAR)
        for m,response in zip(METHODS,maps(a,ref),strict=True):
            _,score,_,(x,y)=cv2.minMaxLoc(response)
            if score<=0. or best[m] is not None and score<=best[m].score:
                continue
            u=(x+X+.5)*w/W-.5
            v=(y+Y+.5)*h/H-.5
            s=D*w/W
            best[m]=Proposal(u-s/2.,v,u+s/2.,v,score,s)
    return best


def error(xy,ref):
    """Maximum endpoint error, in pixels and as a fraction of the reviewed spacing."""
    if not np.isfinite(xy).all() or not np.isfinite(ref).all() or min(xy[2]-xy[0],ref[2]-ref[0])<=0:
        raise ValueError('need two ordered endpoints')
    def gap(r):
        return hypot(r[0]-r[2],r[1]-r[3])
    residual=max(hypot(xy[j]-ref[j],xy[j+1]-ref[j+1]) for j in (0,2))
    return residual,residual/gap(ref),gap(xy)/gap(ref)-1.
