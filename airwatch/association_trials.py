"""Paired report reassignment study on simultaneous images or projected points."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .age_provenance import Tags
from .age_provenance_trials import histories
from .association_streams import captured, projected, px, CASES
from .optical_bridge import bridge,restore
from .report_association import infer, METHODS

SHIFTS=(0,-400,-300,-200,-160,-120,-80,-40,40,60,80,100,120,160,200,300,400)


def summarize(link,bad,shift):
    """Audit every supporting slot, including the opening, after assignment."""
    e=link.evidence
    flags=e.classify()
    opened=link.opening>=0
    linked=link.late>=0
    changed=linked&(link.opening!=link.late)
    mismatch=(link.used&bad).any(axis=-1)
    wrong=linked&mismatch.any(axis=-1)
    clean=linked&~wrong
    above,below=flags['ahead'],flags['behind']
    inside=flags['inside']
    precise=(e.lower>=shift-10.)&(e.upper<=shift+10.)
    masks=dict(opened=opened,opening_error=mismatch[:,:5].any(-1),linked=linked,
               changed=changed,wrong=wrong,wrong_same=wrong&~changed,
               scored=e.eligible,scored_wrong=e.eligible&wrong,
               alerts_wrong=(above|below)&wrong,clears_wrong=inside&wrong,
               ahead_clean=above&clean,behind_clean=below&clean,clear_clean=inside&clean,
               unresolved_clean=flags['unresolved']&clean,conflict=flags['conflict'],
               precise=precise&clean)
    return dict(takes=1,trials=len(opened),**{k:int(m.sum()) for k,m in masks.items()})


def schedules(t,delay):
    yield 'fresh',np.zeros_like(t),Tags(0.,1,0.,0.)
    age,tags,_=histories(len(t))['jitter']
    yield 'jitter',age,tags
    step=delay*(t>8.)
    yield 'hidden',step,Tags(0.,1,0.,0.)
    yield 'bounded',step,Tags(0.,(t<8.).astype(int),0.,0.)


def trials(item,shifts=SHIFTS,*,repair=False,short=False):
    info,x,bad,pos,along,actor=item
    draws=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    t,q,keep,delay,noise,vnoise=draws
    methods=METHODS
    if repair:
        methods=('short',) if short else ('bridge',)
        source=bridge(px.pair.replay.QUERIES,x,short=short)
        x=restore(x,source)
        bad=np.take_along_axis(bad,source.clip(min=0),axis=1)&(source>=0)
        changed=(source!=np.arange(x.shape[1]))[q]
    optical=x[q]
    audit=bad[q]
    for age,latency,tags in schedules(t,delay):
        epoch=(t-latency).ravel()
        point=pos(epoch).reshape(noise.shape)+noise
        velocity=((pos(epoch+.05)-pos(epoch-.05))/.10).reshape(noise.shape)+vnoise
        for shift in shifts:
            radio=point+np.where(t>8.,shift,0.)[:,:,None]*along
            for method in methods:
                result=infer(optical,radio,velocity,t,keep,along,'locked' if repair else method,tags)
                key=(info['scene'],info['condition'],age,method,shift)
                counts=summarize(result,audit,shift)
                if repair:
                    # Report raw track changes even though repaired columns stay fixed.
                    switched=(result.used&changed).any(axis=(1,2))
                    wrong=(result.used&audit).any(axis=(1,2))&(result.late>=0)
                    counts.update(changed=int(switched.sum()),wrong_same=int((wrong&~switched).sum()))
                yield key,counts


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('captures',type=Path,nargs='*')
    parser.add_argument('--projection',action='store_true')
    policy=parser.add_mutually_exclusive_group()
    policy.add_argument('--bridge',action='store_true')
    policy.add_argument('--short',action='store_true')
    args=parser.parse_args()
    if bool(args.captures)==args.projection or args.output.exists():
        parser.error('choose captures or projection and a new output path')
    if args.projection:
        runs=(projected(case,seed) for case in CASES for seed in range(383,386))
    else:
        runs=map(captured,args.captures)
    seen=set()
    table=defaultdict(Counter)
    for item in runs:
        run=tuple(item[0].items())
        if run in seen:
            parser.error('duplicate optical take')
        seen.add(run)
        for key,counts in trials(item,repair=args.bridge or args.short,short=args.short):
            table[key].update(counts)
        print('completed',len(seen),flush=True)
    with args.output.open('x',newline='') as target:
        writer=csv.writer(target,lineterminator='\n')
        fields=list(next(iter(table.values())))
        writer.writerow(['scene','condition','age','method','shift_m',*fields])
        for key,counts in sorted(table.items()):
            writer.writerow([*key,*(counts[k] for k in fields)])


if __name__=='__main__':
    main()
