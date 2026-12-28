"""Matched 1 Hz replays with packet-level latency and biased age metadata."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .stereo_acquisition import audit, estimate, px, treatment
from .timing_hints import infer, METHODS, FOLLOWUP

CASES=('fresh','fixed','jitter','burst','ramp','half','outlier','under','over','reset')
EXTRA=('fixed_reset','partial_reset','stuck')


def schedules(t,fixed,seed=371):
    """Generate scenario truth and hypothetical timing hints separately."""
    if t.ndim!=2 or t.shape[1]!=10 or fixed.shape!=(len(t),1) or not np.all(
            (t[:,:5]<6.7)&(t[:,5:]>9.3)):
        raise ValueError('expected five early and five late epochs')
    rng=np.random.default_rng(seed)
    size=(len(t),5)
    jitter=rng.uniform(0.,.8,size)
    noise=rng.uniform(-.05,.05,size)
    missing=rng.random(size)<.5
    bad=np.arange(5)==rng.integers(0,5,(len(t),1))
    burst=np.arange(5)-rng.integers(0,4,(len(t),1))
    ages={'fresh':0.,'fixed':fixed,'fixed_reset':fixed,'burst':fixed*((burst>=0)&(burst<2)),
          'ramp':np.linspace(0.,.8,5)}
    reset=rng.random(size)<.3
    for case in CASES+EXTRA:
        age=np.zeros_like(t,dtype=float)
        age[:,5:]=ages.get(case,jitter)
        reading=age[:,5:].copy()
        if case=='outlier':
            reading[bad]=.8-reading[bad]
        if case in ('under','over'):
            reading+=.30 if case=='over' else -.30
        if case in ('reset','fixed_reset'):
            reading[:]=0.
        if case=='partial_reset':
            reading[reset]=0.
        if case=='stuck':
            reading[:]=.35
        hints=np.full_like(age,np.nan)
        hints[:,5:]=np.clip(reading+noise,0.,.8)
        if case=='half':
            hints[:,5:]=np.where(missing,np.nan,hints[:,5:])
        yield case,age,hints


def summarize(result,wrong):
    ctrl,plus,minus=[result.classify(x) for x in (0.,40.,-40.)]
    clean=~wrong
    lo,hi=result.lower,result.upper
    finite=result.eligible&~ctrl['conflict']
    def n(x):
        return int(x.sum())
    return dict(trials=finite.size,eligible=n(result.eligible),
                suspect=n(result.eligible&wrong),conflict=n(ctrl['conflict']),
                clear=n(ctrl['inside']),alerts=n(ctrl['ahead']|ctrl['behind']),
                unresolved=n(ctrl['unresolved']),
                positive=n(plus['ahead']&clean),negative=n(minus['behind']&clean),
                suspect_hits=n(plus['ahead']&wrong)+n(minus['behind']&wrong),
                wrong_sign=n(plus['behind'])+n(minus['ahead']),
                shifted_clear=n(plus['inside'])+n(minus['inside']),
                shifted_unresolved=n(plus['unresolved'])+n(minus['unresolved']),
                covers=n(finite&clean&(lo<=0.)&(hi>=0.)),
                precise=n(finite&clean&(lo>=-10.)&(hi<=10.)),
                midpoint_near=n(finite&clean&(abs(lo+hi)<=20.)),
                width_sum_m=round(float((hi-lo)[finite].sum()),6))


def optics(base):
    tracks=[px.read(base/i) for i in '01']
    if tracks[0][2]['profile']!=tracks[1][2]['profile']:
        raise ValueError('mixed detector profiles')
    cameras=[treatment(c,'intact',i) for i,c in enumerate(tracks)]
    return estimate(*cameras,'moving')


def evaluate(base,followup=False):
    shot,sky,take=base.name.split('_')
    end,(first,linked),(xyz,v,ok,spans)=optics(base)
    fleet,start,actor,pos,_=px.reference(shot)
    post=np.array([s>=(end or 480)/30. for s,_ in linked[1]],bool)
    near,_=audit(first,linked,fleet,start,actor,post)
    wrong=(spans&~near).any(axis=1)
    along=px.pair.basis()[0]
    draw=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    t,q,keep,fixed,noise=draw[:5]
    speed=v[q]@along
    usable=keep&ok[q]&(speed>=8.)
    suspect=(wrong[q]&usable).any(axis=1)
    cohort='six' if shot in ('trainer','roll42','crossing') else 'earlier'
    for case,age,hints in schedules(t,fixed):
        if not followup and case in EXTRA:
            continue
        # Only the simulator sees age truth. Keep the same optical estimates
        # and receiver noise across every treatment of a given replay.
        report=pos(start+(t-age).ravel()).reshape(noise.shape)+noise
        delta=(report-xyz[q])@along
        methods=METHODS
        if followup:
            methods=FOLLOWUP if case in CASES else METHODS+FOLLOWUP
        for method in methods:
            result=infer(delta,speed,t,usable,hints,method)
            yield dict(cohort=cohort,shot=shot,sky=sky,take=take,case=case,method=method,
                       **summarize(result,suspect))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('--followup',action='store_true')
    p.add_argument('trials',nargs='+',type=Path)
    args=p.parse_args()
    rows=[r for base in args.trials for r in evaluate(base,args.followup)]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
