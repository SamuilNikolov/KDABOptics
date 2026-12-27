"""Bootstrap timing seeds to measure sensitivity to a new calibration sample."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import time

import numpy as np

from . import image_broad as model
from .receiver_results import save

METHODS = ('recalibrated','old_distance','margin','direction','distance')
N = 2000
SEEDS = 64
RANK = 9
RNG = 899000
PANEL = model.base.defense.repeat
METRICS = ('false_union','false_outside','false_large','forward5','backward5')


def resample(peaks,draws,rank=RANK):
    """An observation below its group's top k cannot determine the global top k."""
    if (peaks.ndim!=2 or draws.ndim!=2 or draws.shape[1]!=len(peaks)
            or not np.issubdtype(draws.dtype,np.integer) or np.any(draws<0)
            or np.any(draws>=len(peaks)) or not 1<=rank<=peaks.shape[1]
            or not np.isfinite(peaks).all()):
        raise ValueError('bad seed groups or order statistic')
    top = np.sort(peaks,axis=1)[:,-rank:]
    stacked = top[draws].reshape(len(draws),-1)
    return np.partition(stacked,-rank,axis=1)[:,-rank]


def collect(ds,models,old,spec,salt,check,*,test=False):
    n = len(ds[1])
    peaks = {m:np.zeros(n) for m in METHODS}
    outside,large = {},{}
    for c in (*model.PROTECT,'outside') if test else model.PROTECT:
        check()
        tags = model.fixture(ds,c,salt)[0]
        batches = model.base.batches(ds,tags)
        for i,(idx,t,a,b,x,labels,y) in enumerate(batches):
            screens = model.screens(a,b,x,models,old,spec['weights'])
            for m in METHODS:
                ok,z,point = screens[m]
                if not i:
                    v = np.zeros(n)
                    np.maximum.at(v,idx,np.where(ok,abs(z),0.))
                    if c=='outside':
                        outside[m] = v
                    else:
                        np.maximum(peaks[m],v,out=peaks[m])
                if test and c=='large':
                    large.setdefault(m,[]).append((idx,t,(ok,z,point),labels,y))
            if not test or c!='large':
                break
    return peaks,outside,large


def counts_at(cut,peaks,outside,large):
    n = len(peaks)
    first = model.base.sparse.report.first
    calls = [first(n,idx,screen,labels,y,'pair',cut,t) for idx,t,screen,labels,y in large]
    out = model.base.sparse.report.outcomes(calls)
    return np.array([(peaks>cut).sum(),(outside>cut).sum(),out['control'].sum(),
                     out['forward']['precise'].sum(),out['backward']['precise'].sum()],int)


def published():
    def read(name):
        path = model.MODEL.with_name(name+'.csv')
        with path.open(encoding='utf8',newline='') as f:
            return list(csv.DictReader(f))
    rows = {(v['method'],v['channel']):v for v in read('image_broad') if v['subset']=='all'}
    unions = {v['method']:v for v in read('image_broad_controls') if v['suite']=='trained'}
    result = {}
    for m in METHODS:
        a = rows[m,'large']
        result[m] = np.array([unions[m]['false'],rows[m,'outside']['control'],a['control'],
                              a['forward_precise'],a['backward_precise']],int)
    return result


def interval(method,metric,original,values):
    lo,mid,hi = np.quantile(values,[.025,.5,.975],method='nearest')
    return dict(method=method,metric=metric,draws=len(values),original=original,
                p025=lo,p50=mid,p975=hi,minimum=values.min(),maximum=values.max(),
                above=int((values>original).sum()),below=int((values<original).sum()),
                positive=int((values>0).sum()),distinct=len(np.unique(values)))


def evaluate(root,deadline):
    def check():
        if (root/'STOP').exists() or time.time()>=deadline:
            raise TimeoutError('stopped before report')
    check()
    spec = model.validate(json.loads(model.MODEL.read_text()))
    old = model.source_model()
    models = model.base.band.load_models()
    cal = model.base.sparse.epoch.study.data(root,'cal')
    calpeaks,_,_ = collect(cal,models,old,spec,881000,check)
    check()
    ds = PANEL.data(root,name=PANEL.BROAD)
    peaks,outside,large = collect(ds,models,old,spec,model.SALT,check,test=True)
    targets = published()
    results = {}
    for m in METHODS:
        cut = np.sort(calpeaks[m])[-RANK]
        if abs(cut-spec['cuts'][m]['cut'])>1.e-10:
            raise ValueError('different calibration cutoff')
        reference = counts_at(spec['cuts'][m]['cut'],peaks[m],outside[m],large[m])
        if not np.array_equal(reference,targets[m]):
            raise ValueError(f'published result mismatch for {m}')
    draws = np.random.default_rng(RNG).integers(SEEDS,size=(N,SEEDS))
    rows = []
    for m in METHODS:
        cuts = resample(calpeaks[m].reshape(SEEDS,-1),draws)
        unique,idx = np.unique(cuts,return_inverse=True)
        table = []
        for cut in unique:
            check()
            table.append(counts_at(cut,peaks[m],outside[m],large[m]))
        values = np.asarray(table)[idx]
        results[m] = values
        rows.append(interval(m,'cut',spec['cuts'][m]['cut'],cuts))
        for k,name in enumerate(METRICS):
            rows.append(interval(m,name,targets[m][k],values[:,k]))
        print(m,len(unique),flush=True)
    delta = results['direction']-results['recalibrated']
    reference = targets['direction']-targets['recalibrated']
    for k,name in enumerate(METRICS):
        rows.append(interval('paired',name,reference[k],delta[:,k]))
    check()
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=3600.:
        p.error('use a deadline within the next hour')
    if a.out.exists():
        p.error('choose a fresh path')
    save(a.out,evaluate(a.root,a.until.timestamp()))
