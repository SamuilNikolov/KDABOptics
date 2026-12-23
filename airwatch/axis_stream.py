"""Local JSONL component estimates with clock and drift sensitivity."""
import argparse
import json
import math
from pathlib import Path
import sys

from .arrival import ArrivalQueue,lines
from .axis_profile import compare
from .clock_stream import Window,released
from .height_trial import ARMS,select


def stream(events,queue,target,hz=5,duration=6.,sigma=3.,bound=.25,model='constant'):
    if not 0.<sigma<math.inf or not 0.<=bound<=1. or model not in ARMS:
        raise ValueError('invalid model or uncertainty')
    window = Window(hz,duration)
    previous = None
    for stamp,point,estimate,when,simulated,epoch in released(events,queue,target,hz):
        if previous!=epoch:
            window = Window(hz,duration)
            previous = epoch
        row = dict(window.push(stamp,point,estimate),id=target,t=stamp,decision_s=when,
                   simulated_flush=simulated,epoch=epoch)
        if row['status']=='ready':
            t,_,_,r,v,p,_,_ = zip(*window.samples)
            candidates = ('constant','horizontal','lateral') if model=='selected' else (model,)
            fits = compare(t,r,v,p,sigma=sigma,bound=bound,models=candidates)
            mode = select(fits) if model=='selected' and 'loss' in fits['constant'] else candidates[0]
            fit = fits[mode]
            row.update(fit,model=model,mode=mode,midpoint_s=(t[0]+t[-1])/2,
                       report_sigma_m=sigma,bound_s=bound)
        yield row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,help='mixed arrival JSONL, otherwise stdin')
    p.add_argument('--id',required=True)
    p.add_argument('--report-hz',type=int,choices=(1,2,5,10),default=5)
    p.add_argument('--hold-ms',type=int,default=250)
    p.add_argument('--duration',type=float,default=6.)
    p.add_argument('--sigma',type=float,default=3.)
    p.add_argument('--bound',type=float,default=.25)
    p.add_argument('--model',choices=ARMS,default='constant')
    args = p.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),queue,args.id,args.report_hz,args.duration,args.sigma,args.bound,args.model):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
