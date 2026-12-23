"""Build deterministic, locally replayable delivery scenarios. Delay assumptions are synthetic."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from .arrival import lines
from .recordings import read
from .reserve_protocol import digest,identifier

PROFILES = ('instant','prompt','bursty','slow')


def arrivals(frames,reports,profile,seed,tick_s=.01):
    """Emit the same measurements with randomized transport times, no retimestamping."""
    if profile not in PROFILES or not .001<=tick_s<=1.:
        raise ValueError('invalid transport settings')
    if not frames or frames[-1]['t']-frames[0]['t']>120.:
        raise ValueError('expected a short nonempty recording')
    start = frames[0]['t']
    out = []
    for kind,rows in (('frame',frames),('report',reports)):
        n = len(rows)
        rng = np.random.default_rng(int(identifier(['delivery841',kind,seed])[:12],16))
        z = rng.normal(size=n)
        spikes = rng.random(n)
        if profile=='instant':
            delay = np.zeros(n)
        elif kind=='frame':
            delay = .018*np.exp(.2*z)
            if profile!='prompt':
                delay += .095*(spikes<.05)
        elif profile=='prompt':
            delay = .025*np.exp(.25*z)
        else:
            delay = (.115 if profile=='bursty' else .36)*np.exp(.50*z)+.25*(spikes<.07)
        for r,d in zip(rows,delay,strict=True):
            if not start-5.<=r['t']<=start+125.:
                raise ValueError('outside recording')
            out.append(dict(kind=kind,arrival_s=float(r['t']+min(d,3.)),data=r))
    # Five seconds covers every supported holdback. Emit ticks after ties.
    stop = max(r['arrival_s'] for r in out)+5.+tick_s
    out.extend(dict(kind='tick',arrival_s=float(t)) for t in np.arange(start,stop,tick_s))
    return sorted(out,key=lambda item:item['arrival_s'])


def verified_inputs(folder):
    receipt = read(folder/'receipt.json')
    rows = []
    for f in ('frames.jsonl','reports.jsonl'):
        path = folder/f
        if digest(path)!=receipt['files'][f]:
            raise ValueError('changed source file')
        with path.open(encoding='utf8') as stream:
            rows.append(list(lines(stream)))
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--profile',choices=PROFILES,default='bursty')
    p.add_argument('--seed',type=int,default=0)
    p.add_argument('--output',type=Path)
    args = p.parse_args()
    events = arrivals(*verified_inputs(args.folder),args.profile,args.seed)
    with args.output.open('x',encoding='utf8',newline='\n') if args.output else sys.stdout as f:
        for event in events:
            print(json.dumps(event,separators=(',',':'),allow_nan=False),file=f)
