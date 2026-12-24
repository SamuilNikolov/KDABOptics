"""Compare timing-feature ablation and paired online confirmation on fresh 1 Hz histories."""
import argparse
from pathlib import Path

import numpy as np

from .sequence_data import records
from .sequence_eval import collect,first,median,paired,write_csv
from .sequence_fit import dataset,fit,infer,load
from .sequence_witness import CASES,read
from .transfer_train import threshold

REPEAT = 770000


def predict(data,m):
    v,q = infer(data.x,m)
    return np.where(data.x[:,13]>2.,v,-np.inf),q[:,1]


def picks(data,active,estimate):
    take = first(data.idx,active,len(data.shifts))
    hit = take>=0
    i = np.maximum(0,take)
    return dict(hit=hit,valid=hit & data.verified[i] & (data.post[i]>0),
                time=data.time[i],motion=data.x[i,1],estimate=estimate[i])


def agreement(a,b):
    """Accept only once both screens have fired. The second input supplies the distance."""
    same = a['motion']*b['motion']>0.
    # Comparing the two event times cancels their common offset. No onset input
    # is needed by this gate. No response if the second screen misses the deadline.
    prompt = np.abs(a['time']-b['time'])<=3.+1.e-7
    return dict(hit=a['hit'] & b['hit'] & same & prompt,valid=a['valid'] & b['valid'],
                time=np.maximum(a['time'],b['time']),motion=b['motion'],estimate=b['estimate'])


def outputs(folder,clock,nets,cuts):
    flags = []
    data = collect(read(folder,clock,flags,REPEAT))
    obs = {'joint':picks(data,np.asarray(flags),data.x[:,1])}
    for name,m in nets.items():
        v,d = predict(data,m)
        obs[name] = picks(data,v>cuts[name],d)
    return (data.seeds,data.profiles,data.types,data.shifts,data.controls),obs


def report(info,choices):
    seed,profile,_,shift,ctrl = info
    metrics = {}
    for name,v in choices.items():
        false = v['hit'][ctrl]
        ok = v['hit'] & v['valid'] & ~false & (v['motion']*shift>0.)
        within = ok & (abs(v['motion']-shift)<=5.)
        adjusted = ok & (abs(v['estimate']-shift)<=5.)
        metrics[name] = dict(false=false,signed=ok,within5=within,corrected=adjusted,
                             ahead=adjusted & (shift>0.),behind=adjusted & (shift<0.))
    for p in CASES:
        use = (profile==p) & (shift!=0.)
        n = int(use.sum())
        for name,v in metrics.items():
            row = dict(profile=p,method=name,controls=n//2,n=n)
            for k,val in v.items():
                row[k] = int(val[use].sum())//(2 if k=='false' else 1)
            row['delay_p50'] = median(choices[name]['time'][use & v['signed']])
            for k in ('corrected','false'):
                x = v[k][use].astype(float)
                y = metrics['eager_history'][k][use].astype(float)
                row[k+'_pp'],row[k+'_se'] = paired(x,y,seed[use])
            yield row


def run(seq,folder,path):
    history = load(path)['history']
    nets = {'history':history,'ablated':fit(dataset(seq),'ablated')}
    c = collect(records(seq,'calibrate'))
    cuts = {k:threshold(c.profiles,c.idx,predict(c,m)[0]) for k,m in nets.items()}
    meta,a = outputs(folder,'declared',nets,cuts)
    other,b = outputs(folder,'eager',nets,cuts)
    if not all(np.array_equal(u,v) for u,v in zip(meta,other)):
        raise ValueError('unpaired arms')
    choices = {k+'_'+name:v for k,block in [('declared',a),('eager',b)] for name,v in block.items()}
    for left,right in [('joint','joint'),('history','joint'),('history','ablated'),('ablated','ablated')]:
        choices[left+'_and_'+right] = agreement(a[left],b[right])
    return list(report(meta,choices))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ('seq','folder','path','out'):
        cli.add_argument(k,type=Path)
    args = cli.parse_args()
    write_csv(args.out,run(args.seq,args.folder,args.path))
