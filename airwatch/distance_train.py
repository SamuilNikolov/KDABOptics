"""Train candidate adjustment scores only on the fit partition of Scan."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import time

import numpy as np

from .distance_model import (FIELDS,GRID,WIDTH,MODES,features,targets,decisions,
                             validate)
from .split_scan_model import gather,owners
from .split_scan_trials import META


def fit(x,y,hidden=True,stop=lambda:False,epochs=20):
    if (x.ndim!=2 or not len(x) or y.shape!=(len(x),len(GRID)+1)
            or not np.isfinite(x).all() or not np.isin(y,[0.,1.]).all()):
        raise ValueError('expected finite features and action labels')
    rng = np.random.default_rng(1182)
    mean,sd = x.mean(axis=0),np.maximum(x.std(axis=0),.05)
    z = np.clip((x-mean)/sd,-4.,4.)
    n,m = z.shape[1],y.shape[1]
    layers = []
    if hidden:
        layers = [rng.normal(0.,1./np.sqrt(n),(n,WIDTH)),np.zeros(WIDTH)]
        n = WIDTH
    base = np.clip(y.mean(axis=0),.001,.999)
    layers.extend([rng.normal(0.,.05,(n,m)),np.log(base/(1.-base))])
    moment,square = ([np.zeros_like(a) for a in layers] for _ in range(2))
    step = 0
    for epoch in range(epochs):
        order = rng.permutation(len(x))
        for i in range(0,len(order),512):
            if i%16384==0 and stop():
                raise InterruptedError('stopped training')
            index = order[i:i+512]
            a = z[index]
            h = np.tanh(a@layers[0]+layers[1]) if hidden else a
            p = 1./(1.+np.exp(-np.clip(h@layers[-2]+layers[-1],-35.,35.)))
            g = (p-y[index])/len(index)
            grad = [h.T@g,g.sum(axis=0)]
            if hidden:
                dh = (g@layers[-2].T)*(1.-h*h)
                grad = [a.T@dh,dh.sum(axis=0),*grad]
            step += 1
            rate = .004*(.25 if epoch>=.8*epochs else 1.)
            for j,(w,d) in enumerate(zip(layers,grad,strict=True)):
                if w.ndim==2:
                    d += .0003*w
                moment[j] = .9*moment[j]+.1*d
                square[j] = .999*square[j]+.001*d*d
                w -= rate*(moment[j]/(1.-.9**step))/(np.sqrt(square[j]/(1.-.999**step))+1e-8)
    return dict(mean=mean.tolist(),sd=sd.tolist(),layers=[w.tolist() for w in layers])


def train(folder,stop):
    a,_,truth = gather(folder,'fit')
    x = a[:,len(META):]
    valid,_,base,full = features(x)
    linked = (a[:,META.index('early')]==0.) & (a[:,META.index('verified')]>0.)
    y = targets(x[valid,FIELDS.index('distance')].astype(float),truth[valid],linked[valid])
    models = {}
    for name in MODES:
        print('fitting',name,len(y),flush=True)
        models[name] = fit((base if name=='motion' else full)[valid],y,name!='linear',stop)
    a,lengths,_ = gather(folder,'tune')
    idx = owners(lengths)
    cuts = {}
    for k,(score,_) in decisions(a[:,len(META):],models).items():
        peak = np.full(len(lengths),-np.inf)
        np.maximum.at(peak,idx,score)
        values = np.sort(peak[::3])
        cuts[k] = float(values[int(np.ceil((len(values)+1)*.98))-1])
    return validate(dict(version=1,fields=list(FIELDS),grid=GRID.tolist(),
                         alpha=.02,cuts=cuts,models=models))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    def stop():
        return time.time()>=a.until.timestamp() or (a.folder.parent/'STOP').exists()
    if not stop() and not a.model.exists():
        started = time.monotonic()
        spec = train(a.folder,stop)
        if not stop():
            with a.model.open('x',encoding='utf8',newline='\n') as f:
                json.dump(spec,f,allow_nan=False,indent=2)
                f.write('\n')
            print('wall_s',round(time.monotonic()-started,3),'cuts',spec['cuts'],flush=True)
