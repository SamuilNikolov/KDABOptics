"""Cheap stationary-camera sweep. Operates on one aperture at native resolution."""
from collections import deque

import cv2
import numpy as np

W, H = 96, 56
SCALES = (64, 96, 144, 216, 324)
SWEEPS = ('basic','persistent','sensitive','timed','split','rank','slow','slow_search')


class Sweep:
    def __init__(self,mode='basic'):
        if mode not in SWEEPS:
            raise ValueError(mode)
        self.mode = mode
        self.raw = None
        self.history = deque(maxlen=48)

    def update(self, image, t):
        self.raw = None
        gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        q = self.history
        if q and (t-q[-1][0]>.45 or t<=q[-1][0] or gray.shape!=q[-1][1].shape):
            q.clear()
        q.append((t,gray))
        if t-q[0][0] < .18:
            return None
        extended = self.mode in ('slow','slow_search')
        horizon = 1.2 if extended else .56
        while len(q)>3 and t-q[1][0]>horizon:
            q.popleft()
        slow = extended and t-q[0][0]>=1.2-1.e-7
        near = .6 if slow else .185
        past = min(q,key=lambda entry:abs(t-entry[0]-near))[1]
        old = q[0][1]
        if slow:
            old = min(q,key=lambda entry:abs(t-entry[0]-1.2))[1]
        elif extended:
            # During warmup, reproduce the ordinary short rank sweep.
            old = next((g for stamp,g in reversed(q) if t-stamp>.56),old)
        change = cv2.min(cv2.absdiff(gray,past),cv2.absdiff(gray,old))
        # Both learned stages were trained with the unfiltered residual. Preserve
        # that signal for outline extraction (split) or both networks (rank).
        if self.mode in ('split','rank') or extended:
            self.raw = gray,change
        if (self.mode in ('persistent','timed','split','rank') or extended) and len(q)>=5:
            # Rain streaks rarely persist at the same pixel on adjacent frames.
            # Retain attenuated new details when a moving edge crosses between frames.
            support_frame = (min(q,key=lambda entry:abs(t-entry[0]-.1))[1]
                             if self.mode!='persistent' else q[-2][1])
            prev = cv2.absdiff(support_frame,old)
            support = cv2.dilate(prev,np.ones((3,5),'u1'))
            change = cv2.addWeighted(cv2.min(change,support),.78,change,.22,0)
        return gray,change

    def short_planes(self):
        """Recover the original rank residual from the same history for silhouette voting."""
        if self.mode!='slow_search':
            raise ValueError('only available with slow_search')
        if self.raw is None:
            return None
        t,gray = self.history[-1]
        if t-self.history[0][0]<1.2-1.e-7:
            return self.raw
        old = next(g for stamp,g in reversed(self.history) if t-stamp>.56)
        past = min(self.history,key=lambda entry:abs(t-entry[0]-.185))[1]
        return gray,cv2.min(cv2.absdiff(gray,past),cv2.absdiff(gray,old))

    @staticmethod
    def peaks(change, limit=6, sensitive=False):
        # Average small blocks first, then retain isolated maxima of local change energy.
        h,w = change.shape
        small = cv2.resize(change,(w//4,h//4),interpolation=cv2.INTER_AREA)
        if sensitive:
            # Extra precision in low-contrast rain. Remove local noise before ranking.
            energy = cv2.subtract(small,cv2.blur(small,(31,23)))
            smooth = cv2.blur(cv2.multiply(energy,4), (6,4),anchor=(3,1))
        else:
            smooth = cv2.blur(cv2.subtract(small,3), (7,4),anchor=(3,1))
        peaks = cv2.dilate(smooth,np.ones((9,17),'u1'))
        ys,xs = np.where((peaks==smooth)&(smooth>=(6 if sensitive else 3)))
        points = []
        for i in np.argsort(-smooth[ys,xs].astype('i'))[:limit*8]:
            x,y = int(xs[i]),int(ys[i])
            if all(abs(x-a)>9 or abs(y-b)>5 for a,b in points):
                points.append((x,y))
                if len(points)>=limit:
                    break
        return [(4*x+2,4*y+4) for x,y in points]


def _window(x,y,span,angle):
    scale = span/64.
    a = np.radians(angle)
    c,s = scale*np.cos(a),scale*np.sin(a)
    # Inverse sampling transform. Positive angles rotate the image clockwise.
    return np.array([[c,s,x-(W-1)*c/2-(H-1)*s/2],[-s,c,y+(W-1)*s/2-(H-1)*c/2]],'f')


def _warp(p,mat):
    return cv2.warpAffine(p,mat,(W,H),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def _sample(planes,x,y,span,angle):
    mat = _window(x,y,span,angle)
    g,d = [_warp(p,mat) for p in planes]
    return _contrast(g,d)


def _contrast(g,d):
    hp = cv2.subtract(g,cv2.GaussianBlur(g,(11,11),2.2),dtype=cv2.CV_32F)
    # Local contrast normalization, independent of the sensor's exposure settings.
    gain = 1./max(3.,cv2.meanStdDev(hp)[1][0,0])
    return hp,d,gain


def extract(planes,x,y,span,angle=0):
    hp,d,gain = _sample(planes,x,y,span,angle)
    return np.stack((hp*gain,d.astype('f')*gain*.55)).clip(-5,5)


def detail_patch(image,change,scale,x,y,span):
    """Native intensity and lower-resolution motion at identical sensor coordinates."""
    g = _warp(image,_window(x,y,span,0))
    if g.ndim==3:
        g = cv2.cvtColor(g,cv2.COLOR_BGR2GRAY)
    d = _warp(change,_window((x+.5)*scale-.5,(y+.5)*scale-.5,span*scale,0))
    hp,d,gain = _contrast(g,d)
    return np.stack((hp*gain,d.astype('f')*gain*.55)).clip(-5,5)


def fill_batch(buf,planes,windows):
    """Write detector inputs in place. Preserve gain precision through the final multiply."""
    if len(windows)>len(buf):
        raise ValueError('too many windows for the network batch')
    for dest,params in zip(buf,windows):
        hp,d,gain = _sample(planes,*params,0.)
        np.multiply(hp,gain,out=dest[0])
        dest[1] = d.astype('f')*gain*.55
    # The clipping boundaries are exactly representable in float32.
    sample = buf[:len(windows)]
    np.clip(sample,-5.,5.,out=sample)


def fill_grouped(buf,planes,windows):
    """Apply one channel-independent Gaussian blur to a batch of intensity crops."""
    if len(windows)>len(buf):
        raise ValueError('too many windows for the network batch')
    if len(windows)<2 or len(windows)>8:
        return fill_batch(buf,planes,windows)
    gray,change = planes
    crops = []
    for params in windows:
        matrix = _window(*params,0.)
        crops.append((_warp(gray,matrix),_warp(change,matrix)))
    stacked = cv2.merge([g for g,_ in crops])
    blurred = cv2.split(cv2.GaussianBlur(stacked,(11,11),2.2))
    for dest,(g,d),low in zip(buf,crops,blurred):
        hp = cv2.subtract(g,low,dtype=cv2.CV_32F)
        gain = 1./max(3.,cv2.meanStdDev(hp)[1][0,0])
        np.multiply(hp,gain,out=dest[0])
        dest[1] = d.astype('f')*gain*.55
    sample = buf[:len(windows)]
    np.clip(sample,-5.,5.,out=sample)
