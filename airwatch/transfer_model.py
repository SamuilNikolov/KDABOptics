"""Small multi-task 1 Hz candidate networks. Training uses CPU Torch, replay uses NumPy."""
from dataclasses import dataclass
import json

import numpy as np

from .latency_bank import FEATURES
from .latency_study import vectorize


@dataclass
class Examples:
    observations: np.ndarray
    correct: np.ndarray
    correction_s: np.ndarray
    weight: np.ndarray


def examples(records):
    """Weight each nonempty history once. The four displaced copies share equal weight."""
    chunks = []
    rows = []
    for r in records:
        for amount,seq in r['rows'].items():
            truth = float(amount)
            for _,early,_,_,x in seq:
                positive = float(not early and truth*x[1]>0.)
                seconds = (truth-x[1])/x[3] if positive else 0.
                weight = (1. if truth else 4.)/len(seq)
                rows.append([*x,positive,seconds,weight])
            if len(rows)>8192:
                chunks.append(np.asarray(rows,dtype=np.float32))
                rows.clear()
    if rows:
        chunks.append(np.asarray(rows,dtype=np.float32))
    m = np.concatenate(chunks)
    return Examples(m[:,:-3],m[:,-3],m[:,-2],m[:,-1])


def inputs(raw,image):
    # Chunking bounds peak memory during training. No timing labels or IDs in raw.
    return np.concatenate([vectorize(raw[i:i+8192],image).astype(np.float32)
                           for i in range(0,len(raw),8192)])


def normalize(x,spec):
    return np.clip((x-spec['center'])/spec['scale'],-5.,5.)


def scale(x,image):
    return dict(image=image,center=x.mean(axis=0,dtype=float).astype('f'),
                scale=np.maximum(x.std(axis=0,dtype=float),.05).astype('f'))


def fit_ridge(data,image=True):
    x = inputs(data.observations,image)
    spec = scale(x,image)
    x = normalize(x,spec)
    x = np.column_stack((x,np.ones(len(x))))
    w = data.weight
    penalty = np.eye(x.shape[1])*max(1.,w.sum()*1.e-4)
    penalty[-1,-1] = 0.
    coeff = np.linalg.solve(x.T@(x*w[:,None])+penalty,x.T@(w*data.correct))
    return dict(spec,kind='ridge',coef=coeff[:-1].astype('f'),intercept=float(coeff[-1]))


def train(data,image,seed=936,epochs=10):
    return train_encoded(data,image,inputs(data.observations,image),seed,epochs)


def train_encoded(data,image,x,seed=936,epochs=10):
    """Share the optimizer across different observation encodings."""
    import torch
    import torch.nn.functional as F
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(seed)
    spec = scale(x,image)
    X = torch.from_numpy(normalize(x,spec))
    y = torch.from_numpy(data.correct)
    w = torch.from_numpy(data.weight)
    w = w/w.mean()
    target = torch.from_numpy(data.correction_s)[:,None]
    model = nn.Sequential(nn.Linear(x.shape[1],48),nn.Tanh(),nn.Linear(48,24),nn.Tanh(),nn.Linear(24,4))
    optimizer = torch.optim.AdamW(model.parameters(),lr=.003,weight_decay=.001)
    quantiles = torch.tensor([.1,.5,.9])
    for epoch in range(epochs):
        model.train()
        for idx in torch.randperm(len(X)).split(2048):
            pred = model(X[idx])
            median = pred[:,1]
            bounds = torch.stack((median-F.softplus(pred[:,2]),median,median+F.softplus(pred[:,3])),1)
            delta = target[idx]-bounds
            pinball = torch.maximum(quantiles*delta,(quantiles-1.)*delta).mean(1)
            classification = F.binary_cross_entropy_with_logits(pred[:,0],y[idx],reduction='none')
            loss = (w[idx]*(classification+3.*y[idx]*pinball)).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
    layers = [(m.weight.detach().numpy().T.copy(),m.bias.detach().numpy().copy())
              for m in model if isinstance(m,nn.Linear)]
    return dict(spec,kind='neural',layers=layers)


def predict(raw,spec):
    """Return scores and optional 10th, median, 90th displacement predictions in metres."""
    if spec['kind']=='average':
        left,a = predict(raw,spec['left'])
        right,b = predict(raw,spec['right'])
        return (left+right)*.5,(a+b)*.5
    raw = np.asarray(raw,dtype=np.float32)
    if raw.ndim!=2 or raw.shape[1]!=len(FEATURES) or not len(raw):
        raise ValueError('expected a nonempty candidate matrix')
    if not (np.isfinite(raw[:,[0,1,2,3]]).all() and np.all(raw[:,3]>0)):
        raise ValueError('invalid kinematics')
    return predict_encoded(raw,spec,inputs(raw,spec['image']))


def predict_encoded(raw,spec,x):
    x = normalize(x,spec)
    if spec['kind']=='ridge':
        return x@spec['coef']+spec['intercept'],None
    for w,b in spec['layers'][:-1]:
        x = np.tanh(x@w+b)
    w,b = spec['layers'][-1]
    v = x@w+b
    c = v[:,1]
    seconds = np.column_stack((c-np.logaddexp(0.,v[:,2]),c,c+np.logaddexp(0.,v[:,3])))
    return v[:,0],raw[:,1,None]+seconds*raw[:,3,None]


def restore(data):
    """Load exported parameters without accepting pickled objects or executable code."""
    model = dict(data)
    for k in ('center','scale','coef'):
        if k in model:
            model[k] = np.asarray(model[k],dtype='f')
    if model['kind']=='neural':
        model['layers'] = [(np.asarray(a,dtype='f'),np.asarray(b,dtype='f')) for a,b in model['layers']]
    elif model['kind']!='ridge':
        raise ValueError('unknown candidate model')
    score,interval = predict([[1.]*len(FEATURES)],model)
    if not np.isfinite(score).all() or (interval is not None and not np.isfinite(interval).all()):
        raise ValueError('non-finite model')
    return model


def load(path):
    with path.open(encoding='utf8') as f:
        data = json.load(f)
    if tuple(data['features'])!=FEATURES:
        raise ValueError('wrong candidate schema')
    result = {k:restore(m) for k,m in data['models'].items()}
    for m in result.values():
        if not all(np.isfinite(m[k]) for k in ('camera_cut','cut')):
            raise ValueError('invalid decision threshold')
    return result


def decisions(raw,model):
    values = np.asarray(raw,dtype=np.float32)
    if model['kind']=='consensus':
        a,b,x = decisions(values,model['left'])
        c,d,y = decisions(values,model['right'])
        return a & c,b & d,(x+y)*.5
    scores,interval = predict(values,model)
    direct = scores>model['cut']
    supported = (scores>model['camera_cut']) & (values[:,13]>2.)
    return direct,supported,interval
