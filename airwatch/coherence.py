"""Score a camera-supported displacement without access to simulation outcomes."""
from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from .coherence_run import FIELDS

OBS = ('speed','z','scatter','sigma','velocity','camera_mps','information','raw','gap',
       'age_change','opt_before','opt_after','lever','coverage','speed_change','cadence_noise')


def field(rows,name):
    return rows[...,FIELDS.index(name)]


def inputs(rows):
    return {name:field(rows,name).astype(float) for name in OBS}


def design(obs,camera=True):
    # Sign invariance avoids learning that only a backward jump can be hidden age.
    speed = np.maximum(obs['speed'],8.)
    raw = obs['raw']
    delta = raw/speed
    mag = abs(delta)
    sigma = obs['sigma']/speed
    gap = obs['gap']
    age = obs['age_change']
    parts = [mag,mag-sigma,np.maximum(0.,mag-.65),abs(raw),obs['z'],obs['scatter'],
             abs(gap),abs(age),abs(delta+gap),abs(delta+age),abs(delta-age),
             abs(obs['velocity']),abs(obs['speed_change']),obs['cadence_noise']]
    if camera:
        weight = obs['coverage']
        before,after = obs['opt_before'],obs['opt_after']
        parts += [weight,obs['lever'],weight*abs(before),weight*abs(after),
                  weight*abs(after-before),weight*abs(after-before-delta),
                  abs(obs['camera_mps']),abs(obs['velocity']-obs['camera_mps']),
                  np.log1p(obs['information'])]
    x = np.stack(parts,axis=-1)
    if not np.isfinite(x).all():
        raise ValueError('invalid input')
    return x


@dataclass(frozen=True)
class Linear:
    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray
    camera: bool

    def score(self,obs):
        x = design(obs,self.camera)
        # A matrix product can reorder floating-point additions with batch shape.
        # A tied control must stay tied when replayed alongside its shifted arms.
        scaled = np.clip((x-self.mean)/self.scale,-6.,6.)
        return np.sum(scaled*self.coef,axis=-1)


def learn(rows,camera=True):
    """Train only on active controls and correctly associated shifted candidates."""
    if rows.ndim!=4 or rows.shape[2]!=3:
        raise ValueError('need pooled trials by case by triplet by field')
    active = field(rows,'active')>0
    positive = ((field(rows,'link')>0)&(field(rows,'early')==0)
                &(field(rows,'raw')*np.array([0.,1.,-1.])>0))
    mask = active & (positive | (np.arange(3)==0))
    y = positive[mask].astype(float)
    if not 0<y.sum()<len(y):
        raise ValueError('need positive and negative candidates')
    # Balance total contributions from controls and shifts. Scores are rankings.
    weights = np.where(y>0,.5/y.sum(),.5/(len(y)-y.sum()))
    x = design(inputs(rows[mask]),camera)
    mean = weights@x
    scale = np.maximum(.001,np.sqrt(weights@((x-mean)**2)))
    x = np.clip((x-mean)/scale,-6.,6.)
    penalty = .005
    def loss(beta):
        logit = x@beta
        val = weights@(np.logaddexp(0.,logit)-y*logit)+.5*penalty*(beta@beta)
        return val,x.T@(weights*(expit(logit)-y))+penalty*beta
    fit = minimize(loss,np.zeros(x.shape[1]),jac=True,method='L-BFGS-B')
    if not fit.success:
        raise RuntimeError(fit.message)
    return Linear(mean,scale,fit.x,camera)


def allowance(obs):
    return np.abs(obs['raw'])/np.maximum(8.,obs['speed'])-.65


def cutoff(score,active,budget=.01):
    """Strict greater-than cut, targeting at most the given control fraction per case."""
    if score.ndim!=2 or active.shape!=score.shape or not 0<=budget<1 or not score.size:
        raise ValueError('need per-case control columns')
    if not np.isfinite(score).all():
        raise ValueError('nonfinite score')
    rank = math.floor(budget*len(score))
    values = np.where(active,score,-np.inf)
    return float(np.partition(values,-1-rank,axis=0)[-1-rank].max())


def train(fit,calibration):
    controls = calibration[:,:,0]
    obs = inputs(controls)
    active = field(controls,'active')>0
    scores = dict(seconds=allowance,report=learn(fit,False).score,fusion=learn(fit,True).score)
    return {name:(method,cutoff(method(obs),active)) for name,method in scores.items()}


def screens(rows,trained):
    active = field(rows,'active')>0
    obs = inputs(rows)
    yield 'original',active
    yield 'bound',active&(allowance(obs)>0)
    for name,(method,threshold) in trained.items():
        yield name,active&(method(obs)>threshold)


def evaluate(rows,released,sizes):
    # Keep accounting separate from screening. Incorrect links do not remove false controls.
    if rows.shape[:-1]!=released.shape or rows.shape[-2]!=3 or sizes.shape!=(len(rows),):
        raise ValueError('inconsistent triplets')
    control = released[...,0]
    estimate = field(rows,'raw')[...,1:]
    truth = sizes[:,None,None]*np.array([1.,-1.])
    valid = (released[...,1:] & (field(rows,'early')[...,1:]==0)
             & (field(rows,'link')[...,1:]>0) & (estimate*truth>0))
    paired = valid & ~control[...,None]
    return dict(false=control,retained=valid,paired=paired,within5=paired&(abs(estimate-truth)<=5.))
