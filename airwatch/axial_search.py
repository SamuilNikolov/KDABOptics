"""Full and reduced scale searches for the two-axis rear cue."""
import cv2
import numpy as np

from .rear_contrast import pairs
from .rear_match import D,SHAPE,SPANS,X,Y,Proposal,gradient,prepare

MODES=('full','alternate','coarse','refine')
REPEATS=4


def scales(mode):
    if mode not in MODES:
        raise ValueError('unknown scale grid')
    step=1 if mode=='full' else 2 if mode=='alternate' else 4
    return list(range(0,len(SPANS),step))


def order(k):
    if not 0<=k<REPEATS:
        raise ValueError('invalid repeat')
    return MODES[k:]+MODES[:k]


def axial(gray,ref,mode):
    """Run only appearance and horizontal/vertical contrast, with optional refinement."""
    h,w=gray.shape
    if gray.dtype!=np.uint8 or gray.ndim!=2:
        raise ValueError('expected 8-bit gray image')
    best=None
    index=None
    checked=[]
    def try_scale(j):
        nonlocal best,index
        spacing=SPANS[j]
        H,W=round(h*D/spacing),round(w*D/spacing)
        if H<SHAPE[0] or W<SHAPE[1]:
            return
        checked.append(j)
        x=cv2.resize(gray,(W,H),interpolation=cv2.INTER_AREA if W<=w else cv2.INTER_LINEAR)
        a=prepare(x)
        light=cv2.matchTemplate(a,ref[0],cv2.TM_CCOEFF_NORMED)
        edge=cv2.matchTemplate(gradient(a),ref[1],cv2.TM_CCOEFF_NORMED)
        signals=cv2.GaussianBlur(a,(0,0),1.)
        contrast=np.minimum(np.minimum(np.roll(signals,4,0),np.roll(signals,-4,0)),
                            np.minimum(np.roll(signals,4,1),np.roll(signals,-4,1)))
        z=np.maximum(contrast-signals,0.)
        score,dy=pairs(z/(z+7.),*light.shape)
        response=.40*((light+edge)*.5)+.60*score
        _,s,_,(l,t)=cv2.minMaxLoc(response)
        if s<=0. or best is not None and (s<best.score or s==best.score and j>=index):
            return
        u=(l+X+.5)*w/W-.5
        v=(t+Y+.5)*h/H-.5
        offset=float(dy[t,l])*h/H
        d=D*w/W
        best=Proposal(u-d/2.,v-offset,u+d/2.,v+offset,s,d)
        index=j
    for j in scales(mode):
        try_scale(j)
    if mode=='refine' and index is not None:
        for j in range(max(0,index-2),min(len(SPANS),index+3)):
            if j not in checked:
                try_scale(j)
    return best,checked
