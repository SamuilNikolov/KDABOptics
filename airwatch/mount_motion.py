"""Image-only stabilization for a vibrating detail mount and a synthetic motion probe."""
from copy import copy

import cv2
import numpy as np

from .fixed_views import homography,pinhole,map_points

WIDTH,HEIGHT,BORDER = 1280,720,16
SENSOR = WIDTH+2*BORDER,HEIGHT+2*BORDER
MODES = ('steady','moving','phase','flow')


def virtual(source):
    """Retain a measured margin for registration and a fixed nominal 720p camera."""
    if (source.w,source.h)!=(1920,1080):
        raise ValueError('requires a Full HD source')
    field = np.degrees(2*np.arctan(WIDTH/(1.5*source.f)))
    return pinhole(WIDTH,HEIGHT,field,source.eye,source.R)


def movement(elapsed):
    """Yaw and pitch test waveform in degrees, anchored at the first exposure."""
    if not np.isfinite(elapsed) or elapsed<0:
        raise ValueError('invalid elapsed seconds')
    t = 2*np.pi*elapsed
    return (.032*np.sin(1.7*t)+.013*np.sin(4.1*t),
            .022*np.sin(2.3*t)+.008*np.sin(5.3*t))


def rotated(lens,elapsed):
    yaw,pitch = np.radians(movement(elapsed))
    c,s = np.cos(yaw),np.sin(yaw)
    a,b = np.cos(pitch),np.sin(pitch)
    result = copy(lens)
    result.R = np.array([[a*c,a*s,b],[-s,c,0],[-b*c,-b*s,a]])@lens.R
    return result


def transform(source,lens,elapsed):
    """Map the complete moving sensor, including its guard pixels, to recorded rays."""
    padded = rotated(lens,elapsed)
    padded.w,padded.h = SENSOR
    padded.active = padded.h
    padded.center = lens.center+BORDER
    return homography(source,padded)[0]


def expose(image,mapping):
    if image.shape!=(1080,1920,3) or image.dtype!=np.uint8:
        raise ValueError('expected only active 1920 by 1080 pixels')
    return cv2.warpPerspective(image,mapping,SENSOR,flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)


def residual(source,lens,mapping,shift):
    """Reprojection diagnostics for scoring only. No motion truth enters registration."""
    positions = np.array([[0.,0.],[WIDTH-1,0.],[0.,HEIGHT-1],[WIDTH-1,HEIGHT-1],lens.center])
    target = map_points(homography(source,lens)[0],positions)
    actual = map_points(mapping,positions+BORDER+np.asarray(shift))
    errors = np.linalg.norm(target-actual,axis=1)*lens.f/source.f
    return float(errors[-1]),float(errors.max())


class Stabilizer:
    """Estimate translation from one fixed reference, without accumulating drift."""
    def __init__(self,method):
        if method not in ('phase','flow'):
            raise ValueError('unknown registration method')
        self.method = method
        self.reference = None

    def phase(self,image):
        # The first input to phaseCorrelate can be modified when windowing.
        shift,score = cv2.phaseCorrelate(self.reference.copy(),image,self.window)
        return np.asarray(shift)*2,float(score),score>=.12

    def flow(self,image):
        if self.points is None or len(self.points)<12:
            return np.zeros(2),0.,False
        points,ok,err = cv2.calcOpticalFlowPyrLK(
            self.reference,image,self.points,None,winSize=(17,17),maxLevel=2,
            criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,14,.02))
        good = (ok.ravel()==1)&(err.ravel()<20)
        shifts = (points-self.points).reshape(-1,2)[good]*2
        if len(shifts)<12:
            return np.zeros(2),0.,False
        median = np.median(shifts,axis=0)
        inliers = np.linalg.norm(shifts-median,axis=1)<=1.5
        support = float(inliers.sum()/len(self.points))
        return median,support,bool(inliers.sum()>=12 and support>=.3)

    def observe(self,sensor):
        if sensor.shape!=(SENSOR[1],SENSOR[0],3) or sensor.dtype!=np.uint8:
            raise ValueError('expected the full padded sensor')
        scaled = cv2.resize(sensor,(SENSOR[0]//2,SENSOR[1]//2),interpolation=cv2.INTER_AREA)
        image = cv2.cvtColor(scaled,cv2.COLOR_BGR2GRAY)
        if self.method=='phase':
            # Use even, FFT-friendly dimensions. Padding 656 to an odd 675
            # shifts the correlation peak by half a sample even on a still frame.
            pad = BORDER//2
            image = image[pad:-pad,pad:-pad].astype(np.float32)
            image -= image.mean()
        if self.reference is None:
            self.reference = image
            if self.method=='phase':
                self.window = cv2.createHanningWindow(image.shape[::-1],cv2.CV_32F)
            else:
                self.points = cv2.goodFeaturesToTrack(image,192,.01,14,blockSize=5)
            return (0.,0.),1.,True
        shift,score,ok = self.phase(image) if self.method=='phase' else self.flow(image)
        if not np.isfinite(score) or not np.isfinite(shift).all() or not ok or max(abs(shift))>BORDER-1:
            return (0.,0.),score if np.isfinite(score) else 0.,False
        return tuple(map(float,shift)),score,True


def extract(sensor,shift):
    if (sensor.shape!=(SENSOR[1],SENSOR[0],3) or sensor.dtype!=np.uint8
            or np.shape(shift)!=(2,) or not np.isfinite(shift).all() or np.max(np.abs(shift))>BORDER-1):
        raise ValueError('invalid sensor or correction outside the guard pixels')
    x,y = shift
    if x==0 and y==0:
        return sensor[BORDER:-BORDER,BORDER:-BORDER]
    center = (SENSOR[0]-1)/2+x,(SENSOR[1]-1)/2+y
    return cv2.getRectSubPix(sensor,(WIDTH,HEIGHT),center)
