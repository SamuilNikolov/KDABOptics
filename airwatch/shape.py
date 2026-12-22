"""A hard mask boundary between the foreground estimator and the type classifier."""
from collections import deque,defaultdict
from pathlib import Path

import cv2
import numpy as np

from .refine import patch

BUNDLE = Path(__file__).parent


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


class Shape:
    def __init__(self,segment=BUNDLE/'mask.onnx',classifier=BUNDLE/'outline.onnx'):
        self.net = cv2.dnn.readNetFromONNX(np.fromfile(segment,dtype=np.uint8))
        self.outline = classifier is not None and Path(classifier).suffix=='.onnx'
        if self.outline:
            self.head = cv2.dnn.readNetFromONNX(np.fromfile(classifier,dtype=np.uint8))
        elif classifier is not None:
            self.weights = np.load(classifier,allow_pickle=False)
        self.tracks = defaultdict(deque)

    def segment(self,g,d):
        gray = g.astype('f')
        hp = gray-cv2.blur(gray,(7,7),borderType=cv2.BORDER_REPLICATE)
        gain = 1/max(3.,cv2.meanStdDev(hp)[1][0,0])
        x = np.stack([hp*gain,d.astype('f')*(.55*gain)]).clip(-5,5)
        self.net.setInput(x[None])
        return self.net.forward()[0,0]>0

    def predict(self,g,d):
        binary = self.segment(g,d)
        vec = descriptor(binary)
        if vec is None:
            return binary,None
        if self.outline:
            self.head.setInput((vec*10).reshape(1,1,28,48))
            logits = self.head.forward()[0]
            q = np.exp(logits-logits.max())
            return binary,q/q.sum()
        return binary,vec@self.weights

    def step(self,planes,t,tr,scale=1.):
        if len(self.tracks)>128:
            self.tracks = defaultdict(deque,{k:q for k,q in self.tracks.items() if q and t-q[-1][0]<.5})
        last = tr.history[-1][1]
        center = (last.center+.5)*scale-.5
        _,result = self.predict(*(patch(plane,*center,last.width*scale) for plane in planes))
        q = self.tracks[tr.ident]
        while q and q[0][0]<=t-1.2:
            q.popleft()
        if result is None:
            return None
        q.append((t,result))
        return np.mean([r for _,r in q],axis=0),len(q)
