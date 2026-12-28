"""Measure false directions when an absolute time bound is missing or wrong."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .absolute_clock import bounds,Timing
from .absolute_gap import estimate
from .age_provenance_trials import histories
from .moving_audit import px,replay,selected,Q,table
from .persistent_trials import instruments


def scenarios(t,q):
    """Bias the instrument output while leaving the aircraft and images alone."""
    age=histories(len(t))['jitter'][0]
    frame,h=instruments(t,q,age)
    yield 'nominal',0,age,frame,h
    for ms in (-600,-400,-200,-100,-50,50,100,200,400,600):
        yield 'age',ms,age,frame,h+ms/1000.
    for ms in (-600,-400,400,600):
        yield 'frame',ms,age,frame+ms/1000.,h
    drop=np.random.default_rng(403).random(t.shape)<.5
    yield 'missing',0,age,frame,np.where(drop,np.nan,h)
    yield 'zero',0,age,frame,np.where(t>8.,0.,h)
    stale=np.where(t>8.,1.4,age)
    yield 'stale',0,stale,frame,instruments(t,q,stale)[1]


def methods(frame,h,keep):
    # The literal control accepts every finite age. Missing entries fall back
    # to the same external age envelope used by the other capped approaches.
    have=keep&np.isfinite(h)
    low=frame-.020+np.where(have,h-.050,0.)
    high=frame+.020+np.where(have,h+.050,.8)
    yield 'literal',Timing(low,high,keep,have,np.zeros(len(h),bool))
    yield 'uncapped',bounds(frame,.020,h,.050,keep,reject_zero=False)
    yield 'withhold',bounds(frame,.020,h,.050,keep,max_age_s=.8)
    for name,extra,frame_extra,zero in (('checked',0.,0.,False),('zero_guard',0.,0.,True),
                                       ('margin200',.2,0.,True),('both200',.2,.2,True)):
        yield name,bounds(frame,.020+frame_extra,h,.050,keep,max_age_s=.8,
                          offset_s=extra,reject_zero=zero,trust_ceiling=True)


def score(t,speed,delta,active,bad,clock,elapsed):
    use=active&clock.available
    fit=estimate(delta,speed,t,use,clock.low,clock.high).late
    wrong=(use&bad).any(-1)
    ok=fit.eligible&~wrong
    late=use&(t>8.)
    violated=(late&((elapsed<clock.low-1.e-8)|(elapsed>clock.high+1.e-8))).any(-1)
    fallback=(late&~clock.measured).any(-1)
    label=fit.classify()
    alert=ok&(label['ahead']|label['behind'])
    def count(mask):
        return int((ok&mask).sum())
    # A fixed late shift translates the absolute interval without changing
    # which pixels, tags or samples entered the estimate.
    minus=fit.classify(-40.)
    plus=fit.classify(40.)
    return Counter(takes=1,trials=len(ok),supported=int(ok.sum()),missing=int((~fit.eligible).sum()),
                   unsupported=int((fit.eligible&wrong).sum()),takes_supported=int(ok.any()),
                   takes_alerted=int(alert.any()),conflict=count(clock.conflict),
                   conflicts_scheduled=int(clock.conflict.sum()),
                   fallback=count(fallback),missed_time=count(violated),
                   false_outside=count(violated&alert),ahead=count(label['ahead']),
                   behind=count(label['behind']),inside=count(label['inside']),
                   unresolved=count(label['unresolved']),negative40=count(minus['behind']),
                   positive40=count(plus['ahead']),reverse40=count(minus['ahead']|plus['behind']),
                   precise=count((fit.lower>=-10.)&(fit.upper<=10.)))


def study(path,stopped):
    if not (path/'complete').is_file():
        raise ValueError('incomplete recording')
    live=(path/'live.json').is_file()
    meta=json.loads((path/('live.json' if live else 'motion.json')).read_text())
    mode='simultaneous' if live else 'registered'
    shot=path.name.split('_')[0]
    if meta['summary']['shot']!=shot or (not live and meta['summary']['mode']!='registered'):
        raise ValueError('capture mismatch')
    fleet,start,actor,point,_=px.reference(shot)
    x,bad,_=selected(*replay(meta),fleet,start,actor)
    axis=px.pair.basis()[0]
    t,q,keep,_,noise,_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    state=x[q]
    speed=state[:,:,1]@axis
    active=keep&np.isfinite(state).all(axis=(2,3))&(speed>=8.)
    for case,ms,age,frame,h in scenarios(t,q):
        if stopped():
            raise InterruptedError('stopped')
        actual=Q[q]-t+age
        point_at_epoch=point(start+(t-age).ravel()).reshape(noise.shape)
        delta=(point_at_epoch+noise-state[:,:,0])@axis
        for name,clock in methods(frame,h,keep):
            yield (mode,case,ms,name),score(t,speed,delta,active,bad[q],clock,actual)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('takes',nargs='+',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    args=p.parse_args()
    if (args.output.exists() or len({p.resolve() for p in args.takes})!=len(args.takes)
            or (args.until is not None and args.until.tzinfo is None)):
        p.error('need new output, distinct captures and a UTC offset for any deadline')
    def stopped():
        return (any((d/'STOP').exists() for d in [args.output.parent,*args.stop_dir])
                or (args.until is not None and datetime.now(timezone.utc)>=args.until))
    records=defaultdict(Counter)
    for i,path in enumerate(args.takes):
        if stopped():
            raise InterruptedError('stopped')
        for key,counts in study(path,stopped):
            records[key].update(counts)
        print(i+1,'/',len(args.takes),flush=True)
    table(args.output,['capture','case','bias_ms','policy'],records)


if __name__=='__main__':
    main()
