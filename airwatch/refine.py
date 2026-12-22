"""Optional low-cost second opinion on track crops. Offline study, no feed access."""
import argparse
from collections import defaultdict,deque
import csv
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .recordings import Recording,WORK,STORE,read,MODELS,evaluation_labels

HOG = cv2.HOGDescriptor((96,56),(16,16),(8,8),(8,8),9)


def gradients(roi):
    a = HOG.compute(roi).reshape(11,6,36)
    # Suppress context near crop edges.
    a = a[1:10,1:5].ravel()
    return a/max(1e-6,np.linalg.norm(a))


def patch(image,x,y,width):
    s = width/64
    matrix = np.array([[s,0,x-47.5*s],[0,s,y-27.5*s]],'f')
    return cv2.warpAffine(image,matrix,(96,56),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def fit():
    with np.load(WORK/'study.npz',allow_pickle=False) as src:
        raw,labels = src['x'][:,0],src['y']
    rng = np.random.default_rng(703)
    features = []
    for g in raw:
        features.append(gradients(g))
        for _ in range(3):
            dx,dy,s = rng.normal(size=3)*[1.8,1.3,.07]
            features.append(gradients(patch(g,47.5+dx,27.5+dy,64*np.exp(s))))
    x = np.stack(features)
    y = np.eye(5,dtype='f')[np.repeat(labels,4)]
    w = np.linalg.solve(x.T@x+.25*np.eye(x.shape[1],dtype='f'),x.T@y)
    np.save(WORK/'hog.npy',w,allow_pickle=False)


class Refiner:
    def __init__(self,path=Path(__file__).with_name('hog.npy')):
        self.weights = np.load(path,allow_pickle=False)
        self.tracks = defaultdict(deque)

    def step(self,gray,t,obs):
        if len(self.tracks)>128:
            self.tracks = defaultdict(deque,{k:q for k,q in self.tracks.items() if q and t-q[-1][0]<.5})
        key = obs['track']
        g = patch(gray,*obs['center_px'],obs['width_px'])
        scores = gradients(g)@self.weights
        history = self.tracks[key]
        history.append((t,scores))
        while history[0][0]<=t-1.2:
            history.popleft()
        h = np.mean([row for _,row in history],axis=0)
        p = np.array([obs['model_scores'][k] for k in MODELS])
        return p,h,(p+h)*.5

    def identify(self,image,t,observations):
        """Resolve the shared-span jet pair without changing localisation or geometry."""
        if not observations:
            return
        gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY) if image.ndim==3 else image
        for obs in observations:
            if obs['family']!='narrowbody_jet':
                continue
            _,h,_ = self.step(gray,t,obs)
            order = np.argsort(-h)
            top = order[0]
            margin = float(h[top]-h[order[1]])
            obs.update(cnn_model=obs['model'],hog_margin=margin,hog_candidate=MODELS[top],
                       type_method='jet-hog')
            # The ridge margin is not a posterior. Do not pick a type on weak evidence.
            obs['model'] = (MODELS[top] if top>=3 and margin>=.14 and
                            len(self.tracks[obs['track']])>=3 else None)


def assess(folder,clip):
    src = Recording(STORE/clip)
    labels = evaluation_labels(src)
    frames = {o['frame']:o for o in read(folder/(clip.replace('/','_')+'.json'))}
    refiner = Refiner(WORK/'hog.npy')
    rows = []
    for i,frame in src.frames():
        if i not in frames:
            continue
        g = cv2.cvtColor(src.crop(frame),cv2.COLOR_BGR2GRAY)
        for obs in frames[i]['observations']:
            start = perf_counter()
            vectors = refiner.step(g,src.times[i],obs)
            elapsed = 1000*(perf_counter()-start)
            if not labels['visible'][i]:
                continue
            error = np.linalg.norm(obs['center_px']-labels['center'][i])/labels['size'][i,0]
            if error>=.25:
                continue
            rows.append((i,error,elapsed,vectors))
    # One estimate per labelled exposure, selected by image-centre distance only for scoring.
    by_index = {}
    for i,e,ms,v in sorted(rows,key=lambda row:-row[1]):
        by_index[i] = (ms,v)
    if not by_index:
        return dict(clip=clip,n=0)
    lat,x = zip(*by_index.values())
    correct = np.stack(x).argmax(2)==MODELS.index(labels['model'])
    return dict(clip=clip,n=len(lat),ms50=np.median(lat),ms95=np.percentile(lat,95),
                **dict(zip(('cnn','hog','average'),correct.mean(0))))


if __name__=='__main__':
    from .score import table
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fit',action='store_true')
    p.add_argument('--name',default='appearance')
    args = p.parse_args()
    cv2.setNumThreads(1)
    if args.fit:
        fit()
    folder = WORK/args.name
    with (folder/'summary.csv').open(encoding='utf8') as f:
        results = [assess(folder,r['clip']) for r in csv.DictReader(f)]
    table(folder/'refinement.csv',results)
