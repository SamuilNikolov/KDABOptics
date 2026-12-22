"""Control for paint shortcuts via flight-held-out tests and a geometry-only recognizer."""
import argparse
import cv2
import numpy as np

from .recordings import WORK, MODELS
from .shape import Shape, descriptor
from .score import table


def fit(data,train,path):
    # Deliberately reads only geometry, never the camera crops.
    rng = np.random.default_rng(212)
    features,labels = [],[]
    for mask,label in zip(data['mask'][train,0],data['y'][train]):
        for k in range(7):
            if k:
                mat = cv2.getRotationMatrix2D((47.5,27.5),rng.uniform(-3,3),rng.uniform(.90,1.12))
                mat[:,2] += rng.uniform(-1,1,2)
                img = cv2.warpAffine(mask,mat,(96,56))
                threshold = rng.uniform(40,145)
            else:
                img,threshold = mask,90
            x = descriptor(img>threshold)
            if x is not None:
                features.append(x)
                labels.append(label)
    x = np.stack(features)
    y = np.eye(len(MODELS),dtype='f')[labels]
    w = np.linalg.solve(x.T@x+.12*np.eye(x.shape[1],dtype='f'),x.T@y)
    np.save(path,w,allow_pickle=False)


def repaint(planes,masks,mode):
    g,d = planes.astype('f')
    plane,tail = masks.astype('f')/255
    if mode=='original':
        return g,d
    if mode=='flat':
        change = plane*(g.mean()+22-g)
    else:
        # Luminance stress tests. Gray of painted area is pulled toward two extremes.
        red_luma = float(cv2.cvtColor(np.array([[[0,0,255]]],'u1'),cv2.COLOR_BGR2GRAY)[0,0])
        target = {'dark_tail':40.,'white_tail':220.,'mid_tail':110.,'red_luma':red_luma}[mode]
        change = tail*(target-g)
    # Approximate motion residual. This is a crop perturbation, not a second exposure.
    return np.clip(g+change,0,255),np.abs(d+change).clip(0,255)


def run(production=False,invariant=False,outline=False):
    from .segment import samples
    data = samples()
    train = data['maneuver']=='departure'
    path = WORK/('shape.npy' if production else 'holdout.npy')
    if outline:
        path = WORK/'outline_fold.onnx'
    elif invariant:
        path = WORK/'paired_holdout.npy'
    else:
        fit(data,np.ones(len(train),bool) if production else train,path)
    if production:
        return
    net = Shape(WORK/'holdout.onnx',path)
    ids = np.flatnonzero(~train)
    truth = data['y'][ids]
    results = []
    sequences = []
    baseline = None
    for mode in ('original','dark_tail','white_tail','mid_tail','red_luma','flat'):
        guesses,dice,vectors = [],[],[]
        for i in ids:
            binary,p = net.predict(*repaint(data['x'][i],data['mask'][i],mode))
            gt = data['mask'][i,0]>90
            guesses.append(int(p.argmax()) if p is not None else -1)
            vectors.append(np.full(5,np.nan) if p is None else p)
            dice.append(2*(binary & gt).sum()/(binary.sum()+gt.sum()))
        pred = np.array(guesses)
        if baseline is None:
            baseline = pred
        accepted = pred>=0
        vectors = np.array(vectors)
        clips,times = data['clip'][ids],data['time'][ids]
        filtered = np.full(len(pred),-1)
        raw = np.full(len(pred),-1)
        for j,(c,t) in enumerate(zip(clips,times)):
            keep = (clips==c)&(times<=t)&(times>t-1.2)&np.isfinite(vectors[:,0])
            if keep.sum()<4 or not accepted[j]:
                continue
            scores = vectors[keep].mean(0)
            raw[j] = scores.argmax()
            if scores.max()>=.39 and np.diff(np.sort(scores)[-2:])[0]>=.18:
                filtered[j] = scores.argmax()
        if mode=='original':
            first,first_raw = filtered,raw
        for label in ['all',*MODELS]:
            use = truth>=0 if label=='all' else truth==MODELS.index(label)
            common = (filtered>=0)&(first>=0)&use
            both = (raw>=0)&(first_raw>=0)&use
            sequences.append(dict(scenario=mode,actor=label,n=int(use.sum()),
                             accepted=int(((filtered>=0)&use).sum()),correct=int(((filtered==truth)&use).sum()),
                             paired=int(common.sum()),switches=int(((filtered!=first)&common).sum()),
                             coverage_changes=int((((filtered>=0)!=(first>=0))&use).sum()),
                             ungated_paired=int(both.sum()),ungated_switches=int(((raw!=first_raw)&both).sum())))
        for label in ['all',*MODELS]:
            use = truth>=0 if label=='all' else truth==MODELS.index(label)
            results.append(dict(scenario=mode,actor=label,n=int(use.sum()),
                            available=int(accepted[use].sum()),correct=int((pred[use]==truth[use]).sum()),
                            changed=int((pred[use]!=baseline[use]).sum()),dice=np.mean(np.array(dice)[use])))
    name = 'outline' if outline else 'invariance' if invariant else 'paint'
    table(WORK/(name+'.csv'),results)
    table(WORK/(name+'_tracks.csv'),sequences)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all',action='store_true')
    parser.add_argument('--invariant',action='store_true')
    parser.add_argument('--outline',action='store_true')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    run(args.all,args.invariant,args.outline)
