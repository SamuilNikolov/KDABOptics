"""Causal row-dependent registration from static feature tracks on a padded video."""
import cv2
import numpy as np

from .mount_motion import Stabilizer,SENSOR,BORDER,HEIGHT,WIDTH,extract

MID = (HEIGHT-1)/2
SPAN = SENSOR[1]-1


def warp(shift,slope):
    """Output-to-sensor affine. Slope is displacement across the full padded height."""
    v = np.asarray(shift,float)
    d = np.asarray(slope,float)
    if (v.shape!=(2,) or d.shape!=(2,) or not np.isfinite([v,d]).all()
            or np.max(np.abs(v)+np.abs(d)*MID/SPAN)>BORDER-1):
        raise ValueError('row mapping outside the measured sensor')
    x,y = d/SPAN
    a,b = v+BORDER-MID*d/SPAN
    return np.array([[1,x,a],[0,1+y,b]])


def robust_line(height,motion):
    """Fit two translation components against centered normalized reference row."""
    y = np.asarray(height,float)
    xy = np.asarray(motion,float)
    if (y.ndim!=1 or xy.shape!=(len(y),2) or not np.isfinite(xy).all() or not np.isfinite(y).all()):
        raise ValueError('invalid optical flow')
    if len(y)<12 or np.std(y)<.08:
        return None
    # Start from endpoint medians then trim the largest residuals.
    lo,hi = np.percentile(y,[25,75])
    low,high = y<=lo,y>=hi
    distance = np.median(y[high])-np.median(y[low])
    if distance<.12:
        return None
    slope = (np.median(xy[high],axis=0)-np.median(xy[low],axis=0))/distance
    shift = np.median(xy-y[:,None]*slope,axis=0)
    for radius in (1.5,1.,.8):
        inside = np.linalg.norm(xy-shift-y[:,None]*slope,axis=1)<=radius
        if inside.sum()<12 or np.std(y[inside])<.08:
            return None
        dx = y[inside]-y[inside].mean()
        slope = dx@xy[inside]/(dx@dx)
        shift = xy[inside].mean(axis=0)-y[inside].mean()*slope
    return shift,slope,int(inside.sum())


class RowFlow(Stabilizer):
    """Align to the first frame, optionally estimating its scan bias from the next frame."""
    def __init__(self,readout_ms=None):
        super().__init__('flow')
        if readout_ms is not None and not 0<readout_ms<=1000/30:
            raise ValueError('invalid scan duration')
        self.duration = (readout_ms or 0)*.001
        self.initial = np.zeros(2)
        self.last = None
        self.first_interval = True
        self.slope = np.zeros(2)

    def flow(self,image):
        if self.points is None or len(self.points)<12:
            return np.zeros(2),0.,False
        pts,ok,err = cv2.calcOpticalFlowPyrLK(
            self.reference,image,self.points,None,winSize=(17,17),maxLevel=2,
            criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,14,.02))
        valid = (ok.ravel()==1)&(err.ravel()<20)
        motion = (pts-self.points).reshape(-1,2)[valid]*2
        y = (self.points.reshape(-1,2)[valid,1]*2+.5)/SPAN-.5
        result = robust_line(y,motion)
        if result is not None and result[2]>=.3*len(self.points):
            shift,self.slope,count = result
            return shift,count/len(self.points),True
        if len(motion)<12:
            return np.zeros(2),0.,False
        shift = np.median(motion,axis=0)
        n = int((np.linalg.norm(motion-shift,axis=1)<=1.5).sum())
        return shift,n/len(self.points),n>=12 and n>=.3*len(self.points)

    def correct(self,sensor,t):
        if not np.isfinite(t) or (self.last is not None and t<=self.last):
            raise ValueError('non-increasing frame clock')
        self.slope = np.zeros(2)
        shift,score,ok = self.observe(sensor)
        if self.last is not None and self.first_interval:
            self.first_interval = False
            if ok and self.duration<=t-self.last<=.05:
                self.initial = np.asarray(shift)*self.duration/(t-self.last)
        self.last = t
        slope = self.slope+self.initial if ok else np.zeros(2)
        try:
            matrix = warp(shift,slope)
        except ValueError:
            slope = np.zeros(2)
        if slope.any():
            view = cv2.warpAffine(sensor,matrix,(WIDTH,HEIGHT),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
        else:
            view = extract(sensor,shift)
        return view,shift,slope.tolist(),score,ok
