"""Small optical screen models with an explicit, limited inference schema."""
import argparse
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path

import numpy as np

from .ray_path import FIELDS

MODELS = ('logistic','paired')
DEFAULT = Path(__file__).resolve().parents[1]/'docs/metrics/latency936/receiver/paths/model.json'


def encode(x):
    if len(x)!=len(FIELDS) or not all(isfinite(v) for v in x):
        raise ValueError('invalid camera features')
    return [max(-8.,min(8.,v)) for v in x]


@dataclass(frozen=True)
class Models:
    weights: dict
    cuts: dict

    def scores(self,x):
        observations = [*encode(x),1.]
        return {name:sum(v*w for v,w in zip(observations,coef,strict=True))
                for name,coef in self.weights.items()}

    def accept(self,x):
        return [k for k,v in self.scores(x).items() if v>self.cuts[k]]

    def write(self,path):
        with path.open('x',encoding='utf8') as f:
            json.dump(dict(fields=FIELDS,weights=self.weights,cuts=self.cuts),f,allow_nan=False,indent=2)
            f.write('\n')

    @classmethod
    def load(cls,path=DEFAULT):
        model = json.loads(path.read_text(encoding='utf8'))
        w,c = model['weights'],model['cuts']
        if (tuple(model['fields'])!=FIELDS or set(w)!=set(MODELS) or set(c)!=set(MODELS)
                or any(len(v)!=len(FIELDS)+1 or not all(isfinite(b) for b in v) for v in w.values())
                or not all(isfinite(v) for v in c.values())):
            raise ValueError('invalid optical model')
        return cls(w,c)


def fit(rows):
    # Each row has an encoded observation, binary label, and history weight.
    x,y,w = zip(*rows)
    x = np.column_stack((x,np.ones(len(x))))
    y,w = np.asarray(y,float),np.asarray(w,float)
    if not np.all(w>0.) or set(y)!={0.,1.}:
        raise ValueError('need positive weights and both classes')
    for k in (0.,1.):
        w[y==k] *= .5/w[y==k].sum()
    theta = np.zeros(x.shape[1])
    penalty = np.eye(len(theta))*.01
    penalty[-1,-1] = 0.
    for _ in range(40):
        p = 1./(1.+np.exp(-np.clip(x@theta,-40.,40.)))
        grad = x.T@((p-y)*w)+penalty@theta
        hess = x.T@((p*(1.-p)*w)[:,None]*x)+penalty
        step = np.linalg.solve(hess,grad)
        theta -= step
        if np.linalg.norm(step)<1.e-8:
            return theta.tolist()
    raise ValueError('logistic solver did not converge')


def train(records):
    ordinary,paired = [],[]
    for r in records:
        if r['role']!='train':
            raise ValueError('train split required')
        for sign,arms in r['arms'].items():
            for move,seq in arms.items():
                for j,item in enumerate(seq):
                    if item['x'] is None:
                        continue
                    x = encode(item['x'])
                    positive = (move=='original' and not item['early'] and item['verified']
                                and item['estimate']*int(sign)>0.)
                    ordinary.append((x,int(positive),1./len(seq)))
                    if move=='original':
                        continue
                    other = arms['original'][j]
                    if (other['x'] is None or not other['verified'] or other['early']
                            or other['estimate']*int(sign)<=0.):
                        continue
                    # A paired ranking objective cancels shared kinematics.
                    delta = np.array(encode(other['x']))-x
                    paired.extend([(delta,1,1./len(seq)),(-delta,0,1./len(seq))])
    return dict(logistic=fit(ordinary),paired=fit(paired))


def calibrate(records,weights):
    # At most 5% of the moved histories can pass on this calibration sample,
    # counting any proposal in a history and pooling both interventions.
    model = Models(weights,{})
    peaks = {k:[] for k in weights}
    for r in records:
        if r['role']!='calibrate':
            raise ValueError('calibration split required')
        for arms in r['arms'].values():
            for move,seq in arms.items():
                if move=='original':
                    continue
                scores = [model.scores(item['x']) for item in seq if item['x'] is not None]
                for k in weights:
                    peaks[k].append(max((v[k] for v in scores),default=float('-inf')))
    cuts = {}
    for k,values in peaks.items():
        cut = sorted(values,reverse=True)[len(values)//20]
        if not isfinite(cut):
            raise ValueError('too few camera proposals to determine an operating point')
        cuts[k] = cut
    return Models(weights,cuts)


if __name__=='__main__':
    from .ray_path_trials import read
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    args = p.parse_args()
    trained = train(read(args.folder,'train'))
    calibrate(read(args.folder,'calibrate'),trained).write(args.output)
