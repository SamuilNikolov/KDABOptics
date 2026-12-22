"""Independent orientation control on randomized, matched aircraft crops."""
import argparse
import cv2
import numpy as np
from .recordings import WORK
from .refine import gradients
from .score import table


def evaluate(path):
    with np.load(path/'paired.npz',allow_pickle=False) as data:
        groups = data['block']
        if set(groups)!={0,1,2}:
            raise ValueError('incomplete set')
        for block in (0,1,2):
            select = groups==block
            for key in ('y','slot'):
                if not np.all(np.sort(data[key][select].reshape(-1,5),axis=1)==np.arange(5)):
                    raise ValueError('five distinct aircraft and positions required')
            for key in ('frame','width','aspect','pitch','roll'):
                if np.any(np.ptp(data[key][select].reshape(-1,5),axis=1)>0):
                    raise ValueError('mismatched condition')
        axes = ['aspect','pitch','roll']
        x = np.stack([gradients(a) for a in data['gray']]).astype(float)
        y = np.column_stack([data[k] for k in axes])
        train,test = groups!=2,groups==2
        if not np.isfinite(x).all() or np.min(np.linalg.norm(x,axis=1))<.9:
            raise ValueError('empty crop')
        # No family, slot index, numerical width, camera, feed or pose enters the model.
        a,b = x[train],y[train]
        baseline = np.median(b,axis=0)
        weights = np.linalg.solve(a.T@a+.1*np.eye(a.shape[1]),a.T@(b-baseline))
        rows = []
        for method,pred in [('constant',baseline),('HOG_ridge',x[test]@weights+baseline)]:
            delta = np.abs(pred-y[test])
            for axis,err in zip(axes,delta.T):
                rows.append(dict(method=method,axis=axis,n=len(err),mae_deg=err.mean(),
                                 median_deg=np.median(err),p95_deg=np.percentile(err,95)))
        table(path/'attitude.csv',rows)
        np.savez(path/'attitude.npz',weights=weights,offset=baseline)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--paired',default='aligned')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    evaluate(WORK/args.paired)
