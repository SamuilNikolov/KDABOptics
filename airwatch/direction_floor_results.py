"""Evaluate calibrated minimum magnitude across matched ageing and speed cases."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .direction_floor import RULES,components,excess,lower
from .forward_report import COLUMNS,OBSERVABLE
from .forward_run import BLOCK,CASES,load_one,manifest,schedule
from .receiver_results import save
from .speed_gate import load

START,MID,END = 1800,2700,4500
LEVELS = (.01,.05)


def blocks(folder,start,end):
    desc = json.loads((folder/'design.json').read_text())
    if desc!=manifest(desc['deadline']) or start%BLOCK or end%BLOCK or start>=end:
        raise ValueError('invalid archive or block range')
    for i in range(start,end,BLOCK):
        ids = range(i,i+BLOCK)
        a = np.stack([load_one(folder/f'{k:06d}.gz',k) for k in ids])
        size = np.array([schedule(k)[1] for k in ids],float)[:,None,None,None,None]
        yield a,size


def arrays(a,size,gate):
    x = {name:a[...,i].astype(float) for i,name in enumerate(COLUMNS)}
    active = x['active']>0.
    valid = active & (x['link']>0.) & (x['early']==0.)
    truth = size*np.array([0.,1.,-1.])[None,None,None,:,None]*valid
    methods = components({k:x[k] for k in OBSERVABLE},gate)
    return active,truth,methods


def peak(values):
    # One draw and camera clip, all timing faults, signs and both horizons.
    return np.max(values,axis=(-3,-2,-1))


def fit(data,gate):
    scores = {m:[] for m in RULES}
    for a,size in data:
        active,truth,bank = arrays(a,size,gate)
        for m,triple in bank.items():
            scores[m].extend(peak(excess(*triple,truth,active)).ravel())
    out = {}
    for alpha in LEVELS:
        out[alpha] = {}
        for m in RULES:
            values = np.sort(scores[m])
            rank = int(np.ceil((len(values)+1)*(1.-alpha)))
            if not 0<rank<=len(values) or not np.isfinite(values[rank-1]):
                raise ValueError('insufficient calibration histories')
            out[alpha][m] = max(0.,float(values[rank-1]))
    return out


def evaluate(a,size,gate,config):
    active,truth,bank = arrays(a,size,gate)
    for alpha,cuts in config.items():
        for m,triple in bank.items():
            claim = lower(*triple,cuts[m])*active
            actual = np.maximum(0.,np.sign(claim)*truth)
            too_high = abs(claim)>actual
            violations = too_high.any(axis=(2,3,4))
            yield (alpha,m,'joint','all','all'),dict(groups=violations.size,over=violations.sum())
            for h,seconds in enumerate((0.,3.5)):
                for threshold in (0.,10.,25.):
                    called = abs(claim[...,h])>threshold
                    ctrl = called[...,0]
                    report = called[...,1:]
                    excess_m = too_high[...,h][...,1:]
                    correct = report & ~excess_m & ~ctrl[...,None]
                    def count(v):
                        return v.sum(axis=(0,1,3))
                    counts = dict(controls=np.full(len(CASES),ctrl.shape[0]*ctrl.shape[1]),
                        false=ctrl.sum(axis=(0,1)),responses=count(report),over=count(report & excess_m),
                        supported=count(correct),
                        possible=count(np.broadcast_to((size[...,0]>threshold),report.shape)),
                        n=count(np.ones_like(report)))
                    for i,case in enumerate(CASES):
                        yield (alpha,m,case,seconds,threshold),{k:v[i] for k,v in counts.items()}


def report(data,gate,config):
    bank = {}
    for a,size in data:
        for key,row in evaluate(a,size,gate,config):
            for k,v in row.items():
                bank.setdefault(key,{}).setdefault(k,[]).append(v)
    for (alpha,m,case,h,level),r in bank.items():
        row = dict(alpha=alpha,method=m,case=case,horizon_s=h,above_m=level,
                   cut=config[alpha][m],blocks=len(r['over']))
        row.update({k:int(sum(v)) for k,v in r.items()})
        if case=='joint':
            row['over_pct'],row['over_se'] = ratio(r['over'],r['groups'])
        else:
            ref = bank[alpha,'sigma',case,h,level]
            for k,den in (('false','controls'),('over','n'),('supported','possible')):
                row[k+'_pct'],row[k+'_se'] = ratio(r[k],r[den])
                delta = np.asarray(r[k])-np.asarray(ref[k])
                row[k+'_sigma_pp'],row[k+'_sigma_se'] = ratio(delta,r[den])
        yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    gate = load()
    cuts = fit(blocks(args.folder,START,MID),gate)
    rows = list(report(blocks(args.folder,MID,END),gate,cuts))
    keys = dict.fromkeys((k for r in rows for k in r),'')
    save(args.out,(dict(keys,**r) for r in rows))
