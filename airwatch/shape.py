"""A hard mask boundary between the foreground estimator and the type classifier."""
from collections import deque,defaultdict
from pathlib import Path

import cv2
import numpy as np

from .refine import patch

BUNDLE = Path(__file__).parent
CROP_MODES = ('native','cycle','triple','polarity')


def silhouette(mask):
    # Keep the largest near-centre component and fill paint/window holes.
    if mask.shape!=(56,96) or mask.dtype!=np.bool_:
        raise ValueError('binary foreground only')
    closed = cv2.morphologyEx(mask.astype('u1'),cv2.MORPH_CLOSE,np.ones((2,2),'u1'))
    n,labels,stat,centres = cv2.connectedComponentsWithStats(closed)
    out = np.zeros_like(closed)
    if n<=1:
        return out
    d = np.linalg.norm((centres[1:]-[48,28])*[1.,1.6],axis=1)
    largest = 1+int(np.argmax(stat[1:,4]/(2+d)))
    x,y,w,h,area = stat[largest]
    if area<45 or area>1400 or w<18 or h<4 or d[largest-1]>15:
        return out
    contours = cv2.findContours((labels==largest).astype('u1'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    cv2.drawContours(out,contours,-1,255,cv2.FILLED)
    # Translate to remove most crop centering error. Keep width and relative tail geometry.
    return cv2.warpAffine(out,np.array([[1,0,48-x-w//2],[0,1,28-y-h//2]],'f'),(96,56),
                          flags=cv2.INTER_NEAREST)


def descriptor(mask):
    binary = silhouette(mask)
    # No source pixel, edge strength, colour, texture or focal length reaches this point.
    if not np.any(binary):
        return None
    a = cv2.resize(binary,(48,28),interpolation=cv2.INTER_AREA).astype('f').ravel()
    return a/np.linalg.norm(a)


class OutlineHistory:
    """One causal window per tracker ID, independent of network weights."""
    def __init__(self,history_s=1.2):
        if not .3<=history_s<=12:
            raise ValueError('invalid outline history')
        self.history_s = history_s
        self.tracks = defaultdict(deque)

    def accumulate(self,ident,t,views):
        if len(self.tracks)>128:
            self.tracks = defaultdict(deque,{k:q for k,q in self.tracks.items() if q and t-q[-1][0]<.5})
        q = self.tracks[ident]
        while q and q[0][0]<=t-self.history_s:
            q.popleft()
        if not views:
            return None
        result = views[0] if len(views)==1 else np.mean(views,axis=0)
        q.append((t,result))
        return np.mean([r for _,r in q],axis=0),len(q)


def highpass(g,polarity):
    gray = g.astype('f')
    if polarity:
        # Opposite contrast signs remain symmetric through the spatial filter.
        gray -= 127.5
    hp = gray-cv2.blur(gray,(7,7),borderType=cv2.BORDER_REPLICATE)
    return hp,max(3.,float(cv2.meanStdDev(hp)[1][0,0]))


def motion_rms(d):
    return cv2.norm(d,cv2.NORM_L2)/(d.size**.5)


def motion_option(parser):
    def positive(value):
        candidate = float(value)
        if not np.isfinite(candidate) or candidate<=0:
            raise ValueError('expected positive finite scale')
        return candidate
    parser.add_argument('--motion-scale',type=positive,metavar='RATIO',
                        help='calibrated motion RMS ratio for the primary silhouette network only')


def segment_input(g,d,polarity,motion_scale=None):
    hp,contrast = highpass(g,polarity)
    gain = 1/contrast
    motion_gain = gain
    if motion_scale is not None:
        motion_gain = 1/max(3.,motion_rms(d)/motion_scale)
    # NumPy 2 can promote high-contrast inputs to float64. OpenCV DNN 4.11
    # can silently reuse the previous result after an input type change.
    return np.stack([hp*gain,d.astype('f')*(.55*motion_gain)],dtype=np.float32).clip(-5,5)


class Shape(OutlineHistory):
    def __init__(self,segment=BUNDLE/'mask.onnx',classifier=BUNDLE/'outline.onnx',
                 crop_mode='native',history_s=1.2,*,motion_scale=None):
        super().__init__(history_s)
        if crop_mode not in CROP_MODES:
            raise ValueError('invalid outline sampling configuration')
        self.crop_mode = crop_mode
        if motion_scale is not None and (not np.isfinite(motion_scale) or motion_scale<=0):
            raise ValueError('expected a positive motion scale')
        self.motion_scale = motion_scale
        self.net = cv2.dnn.readNetFromONNX(np.fromfile(segment,dtype=np.uint8))
        self.outline = classifier is not None and Path(classifier).suffix=='.onnx'
        if self.outline:
            self.head = cv2.dnn.readNetFromONNX(np.fromfile(classifier,dtype=np.uint8))
        elif classifier is not None:
            self.weights = np.load(classifier,allow_pickle=False)

    def segment(self,g,d):
        x = segment_input(g,d,self.crop_mode=='polarity',self.motion_scale)
        self.net.setInput(x[None])
        logits = self.net.forward()[0,0]
        if self.crop_mode=='polarity':
            # The segmenter saw both contrast signs during training. Pool the
            # two sets of logits before thresholding. Motion has no sign.
            first = logits.copy()
            x[0] *= -1
            self.net.setInput(x[None])
            logits = first+self.net.forward()[0,0]
        return logits>0

    def predict(self,g,d):
        binary = self.segment(g,d)
        vec = descriptor(binary)
        return binary,self.classify(vec)

    def classify(self,vec):
        if vec is None:
            return None
        if self.outline:
            self.head.setInput((vec*10).reshape(1,1,28,48))
            logits = self.head.forward()[0]
            q = np.exp(logits-logits.max())
            return q/q.sum()
        return vec@self.weights

    def step(self,planes,t,tr,scale=1.):
        last = tr.history[-1][1]
        center = (last.center+.5)*scale-.5
        # Distribute three field widths over successive measurements to average
        # sampling and small scale errors without tripling compute per track.
        widths = (.90,1.,1.10)
        if self.crop_mode=='cycle':
            widths = (widths[self.phase(t)],)
        elif self.crop_mode in ('native','polarity'):
            widths = (1.,)
        views = []
        for width in widths:
            _,result = self.predict(*(patch(plane,*center,last.width*scale*width) for plane in planes))
            if result is not None:
                views.append(result)
        return self.accumulate(tr.ident,t,views)

    def phase(self,t):
        if getattr(self,'last_phase_t',None)!=t:
            self.last_phase_t = t
            self.phase_id = (getattr(self,'phase_id',0)+1)%3
        return self.phase_id


def blend(a,b,w):
    if w==0 or (b is None and w<1):
        return a
    if w==1 or a is None:
        return b
    return a*(1-w)+b*w


def native_gray(image,center,width,mode):
    """Sample only the localized sensor window, keeping the same field as patch()."""
    if mode=='point':
        roi = patch(image,*center,width)
    elif mode=='grid':
        # Four samples within each output pixel, centered on its original coordinate.
        step = width/128
        x,y = center
        matrix = np.array([[step,0,x-95.5*step],[0,step,y-55.5*step]],'f')
        roi = cv2.warpAffine(image,matrix,(192,112),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                             borderMode=cv2.BORDER_REPLICATE)
        roi = cv2.resize(roi,(96,56),interpolation=cv2.INTER_AREA)
    else:
        raise ValueError('expected point or grid sensor sampling')
    return cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY) if roi.ndim==3 else roi


class PairedShape(OutlineHistory):
    """Equal voting from two independently estimated silhouettes on one crop."""
    outline = True

    def __init__(self,primary,mask,head):
        super().__init__(primary.history_s)
        if not primary.outline or primary.crop_mode not in ('native','polarity') or Path(head).suffix!='.onnx':
            raise ValueError('pair requires native or polarity mode and ONNX outline heads')
        self.primary = primary
        self.secondary = Shape(mask,head,'native')

    def fork(self):
        """Share the two serial predictors but keep separate per-track votes."""
        from copy import copy
        branch = copy(self)
        branch.tracks = defaultdict(deque)
        return branch

    def step(self,planes,t,tr,scale=1.,*,sensor=None,sampling=None):
        box = tr.history[-1][1]
        center = (box.center+.5)*scale-.5
        if (sensor is None)!=(sampling is None):
            raise ValueError('sensor image and sampling mode must be supplied together')
        g = (patch(planes[0],*center,box.width*scale) if sensor is None else
             native_gray(sensor,box.center,box.width,sampling))
        d = patch(planes[1],*center,box.width*scale)
        p = blend(self.primary.predict(g,d)[1],self.secondary.predict(g,d)[1],.5)
        return self.accumulate(tr.ident,t,[] if p is None else [p])
