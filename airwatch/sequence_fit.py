"""Train rolling five-report comparisons. No onset or association labels at inference."""
import argparse
import json
from pathlib import Path

import numpy as np

from .latency_bank import FEATURES
from .sequence_data import CHANNELS,SCHEMA,WINDOW,records
from .transfer_model import Examples,inputs,train_encoded,predict_encoded

MODES = ('proposal','motion','history','invariant','balanced')
K = len(FEATURES)


def encode(raw,mode):
    """Fixed suffix of signed velocity innovations, report ages and continuous camera residuals."""
    x = np.asarray(raw,dtype='f')
    if mode not in (*MODES,'ablated') or x.ndim!=2 or x.shape[1]!=len(SCHEMA):
        raise ValueError('wrong sequence input')
    if not (np.isfinite(x[:,[0,1,2,3]]).all() and np.all(x[:,3]>0)):
        raise ValueError('invalid kinematics')
    sign = np.where(x[:,1]<0,-1.,1.).astype('f') if mode=='invariant' else np.ones(len(x),'f')
    summary = x[:,:K].copy()
    summary[:,[0,1,4,14]] *= sign[:,None]
    # Avoid using the length of the initial recording as an implicit clock.
    summary[:,[8,10]] = 0.
    if mode=='ablated':
        # Preserve the physical innovation computed with the reported position
        # epoch. Suppress direct timing metadata and its most obvious proxies.
        summary[:,[12,19,20,21]] = 0.
    base = inputs(summary,mode!='motion')
    if mode=='proposal':
        return base,sign
    window = x[:,K:].reshape(len(x),WINDOW,len(CHANNELS)).copy()
    window[:,:,[0,5]] *= sign[:,None,None]
    if mode=='ablated':
        window[:,:,[1,4]] = 0.
    if mode=='motion':
        window = window[:,:,:5]
    innovation = window[:,1:,0]
    extras = [window.reshape(len(x),-1),innovation/x[:,3:4],np.cumsum(innovation,axis=1)]
    if mode!='motion':
        bearing = window[:,:,5]
        extras += [np.diff(bearing,axis=1),bearing[:,1:]-summary[:,15:16]*innovation]
    z = np.column_stack(extras)
    return np.column_stack((base,np.nan_to_num(z,nan=0.),np.isnan(z).astype('f'))),sign


def dataset(folder):
    chunks,rows = [],[]
    for r in records(folder,'train'):
        for amount,seq in r['rows'].items():
            truth = float(amount)
            for _,post,_,x in seq:
                # These labels are used only for training. A positive example needs
                # two reports after the injected change and two from before it.
                present = 2<=post<=x[8]+x[9]-2
                good = float(present and truth*x[1]>0.)
                err = (truth-x[1])/x[3] if good else 0.
                weight = (1. if truth else 4.)/len(seq)
                core = float(r['profile'] in ('hidden','recovery','ordinary'))
                rows.append([*x,good,err,weight,core])
            if len(rows)>4096:
                chunks.append(np.asarray(rows,dtype='f'))
                rows.clear()
    if rows:
        chunks.append(np.asarray(rows,dtype='f'))
    return np.concatenate(chunks)


def fit(data,mode):
    if mode=='balanced':
        data = data[data[:,-1]>0.]
    x = data[:,:-4]
    encoded,sign = encode(x,mode)
    examples = Examples(x,data[:,-4],data[:,-3]*sign,data[:,-2])
    model = train_encoded(examples,mode!='motion',encoded,seed=937,epochs=12)
    return dict(model,mode=mode)


def infer(raw,model):
    raw = np.asarray(raw,dtype='f')
    x,sign = encode(raw,model['mode'])
    normalized = raw[:,:K].copy()
    normalized[:,1] *= sign
    logits,interval = predict_encoded(normalized,model,x)
    return logits,np.where(sign[:,None]<0,-interval[:,::-1],interval)


def restore(m):
    spec = dict(m)
    spec['layers'] = [(np.asarray(w,dtype='f'),np.asarray(b,dtype='f')) for w,b in m['layers']]
    for key in ('center','scale'):
        spec[key] = np.asarray(m[key],dtype='f')
    scores,ranges = infer(np.ones((1,len(SCHEMA))),spec)
    if not (np.isfinite(scores).all() and np.isfinite(ranges).all() and np.all(spec['scale']>0)):
        raise ValueError('invalid weights')
    return spec


def load(path):
    data = json.loads(path.read_text(encoding='utf8'))
    if tuple(data['schema'])!=SCHEMA:
        raise ValueError('unexpected column order')
    return {k:restore(m) for k,m in data['models'].items()}


def train(folder,path):
    samples = dataset(folder)
    models = {}
    for mode in MODES:
        models[mode] = fit(samples,mode)
        print(mode,flush=True)
    with path.open('x',encoding='utf8') as f:
        json.dump(dict(schema=SCHEMA,models=models),f,default=lambda a:a.tolist(),
                  separators=(',',':'),allow_nan=False)
        f.write('\n')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error('use a fresh output file')
    train(args.folder,args.out)
