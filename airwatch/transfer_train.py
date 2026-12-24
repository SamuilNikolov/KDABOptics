"""Learn timing-robust 1 Hz optical scores on disjoint aircraft and timing histories."""
import argparse
from itertools import chain
import json
from pathlib import Path

import numpy as np

from .latency_bank import FEATURES,PROFILES
from .latency_study import batches
from .transfer_data import held,extra,TRAIN,CAL
from .transfer_model import examples,fit_ridge,predict,train


def known(bank,split):
    return (r for r in batches(bank,*split) if not held(r['clip']))


def collect_controls(records):
    groups,rows,idx = [],[],[]
    for i,r in enumerate(records):
        groups.append(r['profile'])
        for _,_,_,_,x in r['rows']['0']:
            idx.append(i)
            rows.append(x)
    return np.asarray(groups),np.asarray(idx),np.asarray(rows,dtype='f')


def threshold(groups,idx,scores,rate=.01):
    if not 0<=rate<1 or np.isnan(scores).any():
        raise ValueError('invalid false response target or scores')
    maxima = np.full(len(groups),-np.inf)
    np.maximum.at(maxima,idx,scores)
    # Alert on strictly greater scores. Empty control histories count in n.
    limits = []
    for group in np.unique(groups):
        vals = np.sort(maxima[groups==group])
        limits.append(vals[-1-int(rate*len(vals))])
    cut = max(limits)
    if not np.isfinite(cut):
        raise ValueError('insufficient observed maxima')
    return float(cut)


def calibrate(controls,model):
    groups,idx,x = controls
    scores,_ = predict(x,model)
    optical = np.where(x[:,13]>2.,scores,-np.inf)
    model['camera_cut'] = threshold(groups,idx,optical)
    model['cut'] = threshold(groups,idx,scores)


def fit(bank,other):
    controls = collect_controls(known(bank,CAL))
    if set(controls[0])!=set(PROFILES):
        raise ValueError('missing calibration profiles')
    models = {}
    def save(key,model):
        calibrate(controls,model)
        models[key] = model
        print(key,model['cut'],model['camera_cut'],flush=True)
    x = examples(known(bank,TRAIN))
    save('ridge',fit_ridge(x))
    save('motion',train(x,False))
    save('fusion',train(x,True))
    del x
    # The paired 32-seed comparison holds the number of generated histories fixed.
    save('fixed32',train(examples(known(bank,(TRAIN[0],32))),True))
    save('continuous',train(examples(extra(other,'continuous')),True))
    save('mixed',train(examples(chain(known(bank,TRAIN),extra(other,'continuous'))),True))
    return dict(features=FEATURES,models=models)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('bank',type=Path)
    cli.add_argument('other',type=Path)
    cli.add_argument('output',type=Path)
    args = cli.parse_args()
    if args.output.exists():
        cli.error('choose a fresh model filename')
    trained = fit(args.bank,args.other)
    with args.output.open('x',encoding='utf8') as f:
        json.dump(trained,f,default=lambda a:a.tolist(),allow_nan=False,separators=(',',':'))
        f.write('\n')
