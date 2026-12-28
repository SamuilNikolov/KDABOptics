"""Calibration challenges on fixed image correspondences and synthetic controls."""
import argparse
from collections import Counter,defaultdict
import csv
from pathlib import Path
import zlib

import numpy as np

from .camera_geometry_replay import prepare,perturb,score
from .resection import solve

CASES=('spread','mislabel','noisy','strip','single_depth','biased','independent')
POLICIES=('as_is','surveyed','unmoved','free')


def landmarks(lens,seed,case):
    """Generate one static 3D-to-pixel survey independently of all aircraft."""
    if case not in CASES:
        raise ValueError('invalid landmark layout')
    rng=np.random.default_rng(seed)
    fit=np.arange(36)<24
    x=np.arange(36)%6
    y=np.arange(36)//6
    # Interleave the two check rows vertically with fit rows.
    v=np.array([.34,.46,.58,.70,.40,.64])[y]
    xy=np.column_stack((.10+.16*x,v))+rng.uniform(-.026,.026,(36,2))
    if case=='strip':
        xy[:,1]=.52+.08*(xy[:,1]-.52)
    uv=xy*np.array([lens.w,lens.h])
    depth=rng.uniform(450.,2050.,len(uv))
    if case=='single_depth':
        depth=1100.+.02*(depth-1100.)
    rays,_=lens.rays(uv)
    xyz=lens.eye+rays*depth[:,None]
    xyz+=rng.normal(0.,.03,xyz.shape)
    measured=uv+rng.normal(0.,1.50 if case=='noisy' else .35,uv.shape)
    if case=='mislabel':
        measured[[1,7,14,20]]=measured[[20,14,7,1]]
    if case in ('biased','independent'):
        measured[fit if case=='independent' else slice(None),0]+=5.
    return xyz,measured,fit


def estimate(a,b,axis,seed,case,policy):
    """Only camera B is perturbed. Camera A is the fixed reference."""
    if policy not in POLICIES:
        raise ValueError('unknown policy')
    rough=b
    for parameter,offset in [('yaw_deg',.1),('pitch_deg',-.1),('zoom_pct',5.)]:
        _,rough=perturb(a,rough,axis,parameter,offset)
    if policy!='surveyed':
        _,rough=perturb(a,rough,axis,'spacing_m',1.)
    if policy=='as_is':
        return rough,'unchecked',None
    obs=landmarks(b,seed,case)
    decision=solve(rough,*obs,move=policy=='free')
    return decision.lens,decision.status,decision.check_rmse


def summarize(rows):
    errors=[]
    hold=[]
    totals=Counter()
    for status,rms,n,values in rows:
        totals.update(takes=1,scheduled=n)
        if rms is not None:
            hold.append(rms)
        if status not in ('unchecked','accepted'):
            totals.update(rejected=1,withheld=n)
        else:
            if len(values)!=n:
                raise ValueError('changed evaluation schedule')
            errors.extend(v for v in values if v is not None)
    result={k:totals[k] for k in ('takes','scheduled','rejected','withheld')}
    result.update(scored=len(errors),lost=totals['scheduled']-totals['withheld']-len(errors),
                  outside20=sum(int(abs(v[0])>20.) for v in errors),
                  checks=len(hold),median_check_px=round(float(np.median(hold)),3) if hold else '')
    for j,label in enumerate(('along_m','horizontal_m','up_m','along_mps','change_m')):
        for q in (50,90):
            result[f'{label}_abs_p{q}']=(round(float(np.percentile(np.abs(
                [v[j] for v in errors]),q)),3) if errors else '')
    return result


def trial(base,draws):
    prepared=prepare(base)
    if prepared is None:
        return
    mode,(a,b),axis,observations=prepared
    n=len(observations[-1])
    if not n:
        return
    for seed in range(draws):
        key=zlib.crc32(f'388/{mode}/{base.name}/{seed}'.encode())
        for case in CASES:
            for policy in POLICIES:
                if policy=='as_is' and (case!='spread' or seed):
                    continue
                lens,status,rms=estimate(a,b,axis,key,case,policy)
                errors=list(score(a,lens,axis,observations)) if lens is not None else []
                yield (mode,case,policy),(status,rms,n,errors)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('pairs',nargs='+',type=Path)
    parser.add_argument('--draws',type=int,default=3)
    a=parser.parse_args()
    if (not 1<=a.draws<=20 or a.output.exists()
            or len({p.resolve() for p in a.pairs})!=len(a.pairs)):
        parser.error('use 1..20 draws, distinct inputs and a new output')
    results=defaultdict(list)
    for i,base in enumerate(a.pairs):
        for key,row in trial(base,a.draws):
            results[key].append(row)
        if i%10==9:
            print('processed',i+1,flush=True)
    if not results:
        raise ValueError('no baseline fits')
    with a.output.open('x',newline='') as output:
        writer=csv.writer(output,lineterminator='\n')
        writer.writerow(['capture','case','policy',*summarize([])])
        for key,rows in sorted(results.items()):
            writer.writerow([*key,*summarize(rows).values()])


if __name__=='__main__':
    main()
