"""Separate round dark engine exits from horizontal fence wires and vertical posts."""
import cv2
import numpy as np

from .rear_match import D,X,Y,SHAPE,SPANS,Proposal,prepare,dark_spots,maps

RULES=('combined','axial','cross','round','shape','tilted')


def contrast(a):
    """Contrast against neighbors along x, y and both diagonals at equal radius."""
    x=cv2.GaussianBlur(a,(0,0),1.)
    def opposing(dy,dx):
        # Only interior samples are used for scoring.
        plus=np.roll(x,(dy,dx),axis=(0,1))-x
        minus=np.roll(x,(-dy,-dx),axis=(0,1))-x
        return np.minimum(plus,minus)
    horizontal=opposing(0,4)
    vertical=opposing(4,0)
    main=opposing(3,3)
    other=opposing(3,-3)
    floor=np.minimum(horizontal,vertical)
    # All four axes or the second weakest, to allow a nacelle touching a wing.
    strict=np.minimum(floor,np.minimum(main,other))
    relaxed=np.minimum(np.maximum(horizontal,vertical),
        np.minimum(np.maximum(main,other),np.maximum(floor,np.minimum(main,other))))
    def scale(z):
        z=np.maximum(z,0.)
        return z/(z+7.)
    return scale(floor),scale(strict),scale(relaxed)


def pairs(spots,n,m):
    def view(x,y):
        return spots[Y+y:Y+y+n,X+x:X+x+m]
    trials=[]
    for d in (0,-1,1):
        l,r=view(-D//2,-d),view(D//2,d)
        trials.append(.75*np.minimum(l,r)+.25*np.maximum(l,r))
    best=trials[0]
    dy=np.zeros_like(best,dtype=np.int8)
    for offset,candidate in zip((-1,1),trials[1:]):
        dy[candidate>best]=offset
        best=np.maximum(best,candidate)
    return best,dy


def search(gray,ref,spans=SPANS):
    if gray.ndim!=2 or gray.dtype!=np.uint8:
        raise ValueError('8-bit gray frame required')
    h,w=gray.shape
    out={m:None for m in RULES}
    for spacing in spans:
        if not np.isfinite(spacing) or not 8.<=spacing<=max(h,w):
            raise ValueError('invalid spacing')
        H,W=round(h*D/spacing),round(w*D/spacing)
        if H<SHAPE[0] or W<SHAPE[1]:
            continue
        x=cv2.resize(gray,(W,H),interpolation=cv2.INTER_AREA if W<=w else cv2.INTER_LINEAR)
        _,_,appearance,_,combined=maps(x,ref)
        a=prepare(x)
        signals=contrast(a)
        axial,cross,relaxed=[pairs(z,*appearance.shape) for z in signals]
        local=dark_spots(a)
        shape=pairs(.5*local+.5*signals[-1],*appearance.shape)
        def mix(pair):
            return .40*appearance+.60*pair[0]
        responses=(combined,mix(axial),mix(cross),mix(relaxed),shape[0],mix(shape))
        for rule,score,features in zip(RULES,responses,(None,axial,cross,relaxed,shape,shape),strict=True):
            _,s,_,(l,t)=cv2.minMaxLoc(score)
            if s<=0. or out[rule] is not None and out[rule].score>=s:
                continue
            u=(l+X+.5)*w/W-.5
            v=(t+Y+.5)*h/H-.5
            offset=0 if features is None else float(features[1][t,l])*h/H
            span=D*w/W
            out[rule]=Proposal(u-span/2.,v-offset,u+span/2.,v+offset,s,span)
    return out
