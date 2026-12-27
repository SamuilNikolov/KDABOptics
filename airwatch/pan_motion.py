"""Small grayscale motion proposals after compensating approximate handheld motion."""
from collections import deque
import math

import cv2
import numpy as np


def align(previous,current):
    points = cv2.goodFeaturesToTrack(current,250,.005,9,blockSize=5)
    if points is None or len(points)<12:
        return None
    mapped,ok,err = cv2.calcOpticalFlowPyrLK(current,previous,points,None,
                                            winSize=(21,21),maxLevel=3)
    keep = (ok.ravel()>0)&(err.ravel()<24)
    if keep.sum()<10:
        return None
    transform,inlier = cv2.estimateAffinePartial2D(points[keep],mapped[keep],
                                                  ransacReprojThreshold=2.,maxIters=500)
    if (transform is None or inlier.sum()<max(8,.35*keep.sum()) or
            not .90<=np.linalg.norm(transform[0,:2])<=1.1):
        return None
    return transform


def residual(gray,reference,transform):
    h,w = gray.shape
    old = cv2.warpAffine(reference,transform,(w,h),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REPLICATE)
    # A local envelope tolerates subpixel registration errors at high-contrast edges.
    high = cv2.subtract(gray,cv2.dilate(old,None))
    low = cv2.subtract(cv2.erode(old,None),gray)
    change = cv2.max(high,low)
    # Never interpret a newly uncovered edge strip as an object.
    valid = cv2.warpAffine(np.full_like(reference,255),transform,(w,h),
                           flags=cv2.INTER_NEAREST|cv2.WARP_INVERSE_MAP)
    return cv2.min(change,cv2.erode(valid,np.ones((5,5),np.uint8)))


def proposals(change,scale):
    mask = (change>=18).astype(np.uint8)
    joined = cv2.dilate(mask,np.ones((3,7),np.uint8))
    _,_,stats,_ = cv2.connectedComponentsWithStats(joined,connectivity=8)
    boxes = []
    for left,top,width,height,area in stats[1:].tolist():
        x,y,w,h = left+3,top+1,width-6,height-2
        if not 10<=w<=100 or not 2<=h<=34 or not 1.6<=w/h<=12.:
            continue
        energy = change[y:y+h,x:x+w]
        if (energy>=18).sum()<max(11,w*.85):
            continue
        context = mask[max(0,y-h-6):y+2*h+6,max(0,x-12):x+w+12]
        surroundings = context.sum()-mask[y:y+h,x:x+w].sum()
        if surroundings>.045*(context.size-w*h):
            continue
        strength = float(np.maximum(energy.astype(float)-18,0.).sum())/math.sqrt(w*h)
        if strength<28.:
            continue
        boxes.append((strength,dict(center_px=((x+w/2)/scale,(y+h/2)/scale),
                                    width_px=(w+3)/scale,height_px=max(w*.3,h+3)/scale,
                                    track=-1,model=None)))
    return [box for _,box in sorted(boxes,key=lambda item:-item[0])[:3]]


class PanMotion:
    name = 'Motion after pan compensation'

    def __init__(self):
        self.frames = deque(maxlen=2)
        self.epochs = 0
        self.last = None

    def step(self,meta,image):
        return self.gray_step(meta,cv2.cvtColor(image,cv2.COLOR_BGR2GRAY))

    def gray_step(self,meta,gray):
        t = meta['time_s']
        if not math.isfinite(t):
            raise ValueError('invalid presentation time')
        scale = min(1.,800/max(gray.shape))
        if scale<1:
            gray = cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
        gray = cv2.GaussianBlur(gray,(3,3),.6)
        if (self.last is None or not 0<t-self.last<=.45
                or self.frames[-1].shape!=gray.shape):
            self.frames.clear()
            self.epochs += 1
        self.last = t
        previous = list(self.frames)
        self.frames.append(gray)
        if len(previous)!=2:
            return []
        errors = []
        for ref in previous:
            transform = align(ref,gray)
            if transform is None:
                return []
            errors.append(residual(gray,ref,transform))
        return proposals(cv2.min(*errors),scale)
