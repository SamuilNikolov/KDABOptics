"""Normalize pan, roll and zoom before running the stationary image detector."""
import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from .register_frame import FixedCenter
from .reference_trials import projection


def predict(last,previous,fraction):
    """Predict a pinhole matrix by continuing the last measured rotation and zoom."""
    if not 0.<=fraction<1.:
        raise ValueError('prediction limited to the current update interval')
    if fraction==0.:
        return projection(last)
    if previous is None:
        return None
    turn=Rotation.from_matrix(last.R@previous.R.T).as_rotvec()
    basis=Rotation.from_rotvec(turn*fraction).as_matrix()@last.R
    f=last.f+(last.f-previous.f)*fraction
    if f<=0.:
        return None
    x,y=last.center
    return np.array([[x,f,0.],[y,0.,-f],[1.,0.,0.]])@basis


class Stabilizer:
    """Return images in one fixed calibration. Missing updates invalidate their interval."""
    def __init__(self,lens,period=3):
        if type(period)!=int or not 1<=period<=6 or lens.model!=1:
            raise ValueError('need a pinhole and a valid update cadence')
        self.lens=lens
        self.period=period
        self.keyframe=None
        self.states={}
        self.last=-1
        self.inverse=np.linalg.inv(projection(lens))
        w,h=lens.w,lens.h
        dx,dy=w//8,h//8
        self.rect=dx,dy,w-dx,h-dy
        self.corners=np.array([[[dx,dy],[w-dx-1,dy],[w-dx-1,h-dy-1],[dx,h-dy-1]]],float)

    def visible(self,row):
        l,t,r,b=self.rect
        x,y=row['anchor_px']
        return l+4<=x<r-4 and t+4<=y<b-4

    def rectify(self,image,matrix):
        """Sample only a fixed, fully visible central sensor region."""
        if matrix is None:
            return None
        warp=matrix@self.inverse
        l,t,r,b=self.rect
        xy=cv2.perspectiveTransform(self.corners,warp)[0]
        if (not np.isfinite(xy).all() or (xy<1.).any()
                or (xy>=[self.lens.w-1,self.lens.h-1]).any()):
            return None
        shift=np.array([[1.,0.,l],[0.,1.,t],[0.,0.,1.]])
        out=np.zeros_like(image)
        cv2.warpPerspective(image,warp@shift,(r-l,b-t),dst=out[t:b,l:r],
                            flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
        return out

    def step(self,slot,image):
        if (type(slot)!=int or not self.last<slot or image.shape!=(self.lens.h,self.lens.w,3)
                or image.dtype!=np.uint8 or (self.keyframe is None and slot!=0)):
            raise ValueError('need ordered BGR exposures beginning with the reference')
        self.last=slot
        phase=slot%self.period
        if phase==0:
            gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            if slot==0:
                self.keyframe=FixedCenter(self.lens,gray)
                self.states[slot]=self.lens
            else:
                self.states[slot]=self.keyframe.update(gray).lens
            self.states={s:l for s,l in self.states.items() if s>=slot-self.period}
        base=slot-phase
        current=self.states.get(base)
        if current is None:
            return None
        earlier=self.states.get(base-self.period)
        return self.rectify(image,predict(current,earlier,phase/self.period))
