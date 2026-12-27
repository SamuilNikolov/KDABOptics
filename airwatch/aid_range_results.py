"""Measure transfer beyond training sizes with matched timing and controls."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import aid_distance as m
from . import aid_range_trials as study
from .aid_results import score
from .receiver_results import save


def bias(estimate,first,current,ok):
    pred = np.append(estimate,0.)[first].reshape(-1,3)[:,1:]
    value = np.append(current,0.)[first].reshape(-1,3)[:,1:]
    residual = abs(pred)-abs(value)
    if ok.shape!=residual.shape:
        raise ValueError('missing direction')
    if not ok.any():
        return '',''
    def blocks(z):
        return z.reshape(10,-1).sum(1)
    return m.ratio(blocks(residual*ok),100.*blocks(ok))


def results(folder):
    spec = m.aid.validate(json.loads(m.aid.MODEL.read_text()))
    model = m.validate(json.loads(m.MODEL.read_text()))
    test = study.data(folder,'test')
    role,start,n = study.SETS['test']
    sizes = [study.design('test',i,name)[0] for i in range(start,start+n)
             for name in study.clips(role)]
    controls = {}
    for j,(mode,band) in enumerate(study.CASES):
        take = np.arange(len(test[-1])//3)%len(study.CASES)==j
        meta,rows,x,ns = m.aid.take(test,take)
        size = np.array([a[band] for a in sizes])
        q = m.aid.extract(rows,x,ns,mode in ('clock','both'))
        labels = m.aid.targets(meta)
        parts = dict(m.aid.components(q,spec['weights'][mode]))
        for stress in ([False,True] if mode=='both' else [False]):
            limits = m.aid.limits(q,spec,mode,0,stress)
            for screen in ('verified','learn_step'):
                d = limits[screen]
                first = m.first_pass(abs(d),ns,10.)
                estimates = m.predict(q,d,model['weights'][mode])
                ok,scores = m.errors(d,ns,labels,estimates)
                metrics = score(d,parts[screen],ns,labels,size,10.)
                cal = 'stress' if stress else 'nominal'
                previous = controls.setdefault((mode,cal,screen),metrics['control'])
                if not np.array_equal(previous,metrics['control']):
                    raise ValueError('control differs across sizes')
                for row in m.report(scores,ok,band,mode,screen,cal):
                    label = row['estimate']
                    for key in ('control','claimed','excessive','any_excess','start_ahead',
                                'start_behind','by6','seen'):
                        row[key] = int(metrics[key].sum())
                    if row['supported']!=metrics['supported'].sum():
                        raise ValueError('support mismatch')
                    row['bias_m'],row['bias_se'] = bias(estimates[label],first,labels['current'],ok)
                    row['signed_hits_ahead'] = int(scores[label][1][:,0].sum())
                    row['signed_hits_behind'] = int(scores[label][1][:,1].sum())
                    yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
