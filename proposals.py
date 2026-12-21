"""Pure image-side inference. No geography, labels, flight plan or reports."""
from pathlib import Path
from collections import deque
import numpy as np
import cv2
from detect import Motion,Tracker
ROOT=Path(__file__).resolve().parent
weights=ROOT/'Results/Studies/proposal_weights.npz'

class Patches:
    """Candidate-centred luminance and signed changes at two time offsets."""
    def __init__(self,adaptive=False):
        self.detector=Motion(threshold=8,min_area=1,adaptive=adaptive)
        self.detector.kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(7,7))
        self.history=deque(maxlen=8)
    def __call__(self,bgr):
        candidates=self.detector(bgr)
        self.history.append(self.detector.history[-1])
        if len(self.history)<8:return [],np.empty((0,3,24,24),'f')
        patches=np.empty((len(candidates),3,24,24),'f')
        edge=bgr.shape[1]//3
        for n,q in enumerate(candidates):
            cam=q['camera']
            x,y=q['center']
            a,b,c,d=q['bbox']
            side=min(96,max(12,2*max(c-a,d-b)))
            def crop(im):
                lens=im[cam//3*edge:cam//3*edge+edge,cam%3*edge:cam%3*edge+edge]
                patch=cv2.getRectSubPix(lens,(side,side),(x,y))
                return cv2.resize(patch,(24,24),interpolation=cv2.INTER_LINEAR).astype('f')
            current=crop(self.history[-1])
            patches[n,0]=(current-current.mean())/64
            patches[n,1]=(current-crop(self.history[-3]))/64
            patches[n,2]=(current-crop(self.history[0]))/64
        return candidates,patches

def network():
    from torch import nn
    return nn.Sequential(
        nn.Conv2d(3,12,3,padding=1),nn.ReLU(),nn.MaxPool2d(2),
        nn.Conv2d(12,16,3,padding=1),nn.ReLU(),nn.MaxPool2d(2),
        nn.Conv2d(16,16,3,padding=1),nn.ReLU(),nn.AvgPool2d(2),
        nn.Flatten(),nn.Linear(16*3*3,16),nn.ReLU(),nn.Linear(16,1))

class Classifier:
    def __init__(self,path=weights):
        import torch
        torch.set_num_threads(2)
        self.model=network()
        with np.load(path,allow_pickle=False) as arrays:
            self.model.load_state_dict({k:torch.from_numpy(arrays[k]) for k in arrays.files})
        self.model.eval()
    def __call__(self,patches):
        if len(patches)==0:return []
        import torch
        with torch.inference_mode():
            return self.model(torch.from_numpy(patches)).sigmoid().flatten().tolist()

class ImageTracker:
    """One instance per stationary camera rig. Reset between clips or after a rig movement."""
    def __init__(self,model=None,threshold=.5,adaptive=False):
        self.propose=Patches(adaptive=adaptive)
        self.model=model
        self.threshold=threshold
        self.tracker=Tracker()
        self.i=0
    def step(self,bgr):
        observations,patches=self.propose(bgr)
        if self.model is not None:
            scores=self.model(patches)
            observations=[dict(obs,score=s) for obs,s in zip(observations,scores,strict=True) if s>=self.threshold]
        self.tracker.step(self.i,observations)
        self.i+=1
        return observations
