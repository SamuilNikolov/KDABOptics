"""Train on alternate silhouettes from one exposure, penalizing within-view changes."""
import argparse
import cv2
import numpy as np

from .recordings import WORK
from .shape import Shape, descriptor
from .segment import samples


def alternatives(planes,masks,rng):
    yield planes
    gray,d = planes.astype('f')
    body,tail = masks.astype('f')/255.
    for i in range(6):
        # Train on continuous random luminance ranges, never on test constants.
        target = rng.uniform(15,240)
        delta = tail*(target-gray)
        if i>=3:
            delta += (body-tail)*(rng.uniform(35,218)-gray)*rng.uniform(.3,1.)
        yield (gray+delta).clip(0,255),abs(d+delta).clip(0,255)


def fit(production):
    data = samples()
    rng = np.random.default_rng(638)
    model = Shape(WORK/('mask.onnx' if production else 'holdout.onnx'),classifier=None)
    features,labels,groups = [],[],[]
    train = np.ones(len(data['x']),bool) if production else data['maneuver']=='departure'
    count = 0
    scatter = []
    for i in np.flatnonzero(train):
        masks = []
        for g,d in alternatives(data['x'][i],data['mask'][i],rng):
            masks.append(model.segment(g,d))
        masks.append(data['mask'][i,0]>90)
        groups.append(np.stack([v if v is not None else np.zeros(1344,'f')
                                for v in map(descriptor,masks)]))
        for flip in (False,True):
            group = []
            for mask in masks:
                v = descriptor(np.fliplr(mask) if flip else mask)
                if v is not None:
                    group.append(v)
            if not group:
                continue
            z = np.stack(group)
            features.extend(group)
            labels.extend([data['y'][i]]*len(group))
            scatter.extend(z-z.mean(0))
        count+=1
    x = np.stack(features)
    s = np.stack(scatter)
    target = np.eye(5,dtype='f')[labels]
    print('exposures',count,'examples',len(x),flush=True)
    # Minimize ||XW-Y||^2 + 4 ||(X-X_view_mean) W||^2 + .5 ||W||^2.
    weights = np.linalg.solve(x.T@x+4*(s.T@s)+.5*np.eye(x.shape[1],dtype='f'),x.T@target)
    np.save(WORK/('invariant.npy' if production else 'paired_holdout.npy'),weights,allow_pickle=False)
    np.savez(WORK/('shape_train.npz' if production else 'shape_fold.npz'),
             x=np.stack(groups),y=data['y'][train])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all',action='store_true')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    fit(args.all)
