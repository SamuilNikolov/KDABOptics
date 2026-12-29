"""Paired warning and localization results on originally synchronous detector tracks."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .pixel_warning import DELAYS, LEVELS, ONSET, POINTS, RULES, TICKS
from .turn_study import unpack
from .vector_errors import FIELDS

POST=TICKS>=ONSET


def arrays(db,method,mode,rule,delay):
    data=list(db.execute("""SELECT id,scores,warnings,metrics FROM decisions
                     JOIN scores USING(id,landmark,delay) WHERE landmark=? AND mode=? AND rule=?
                     AND delay=? ORDER BY id""",(method,mode,rule,delay)))
    if [r[0] for r in data]!=list(range(1,126)):
        raise ValueError('unmatched records')
    calibrated=np.array([r[1] is not None for r in data])
    def load(buf,dtype,fill):
        return unpack(buf,(len(TICKS),),dtype) if buf is not None else np.full(len(TICKS),fill)
    scores=np.stack([load(r[1],'<f8',np.nan) for r in data])
    alarms=np.stack([load(r[2],'u1',0) for r in data]).astype(bool)
    errors=np.stack([unpack(r[3],(len(TICKS),len(FIELDS))) for r in data]).astype(float)
    if not np.array_equal(alarms,np.abs(scores)>=4.):
        raise ValueError('wrong threshold')
    return calibrated,np.isfinite(scores),alarms,errors


def measure(base,data,group):
    ready,ok,signal,err=(a[group] for a in data)
    ref_ready,control,stable,original=(a[group] for a in base)
    if (not np.array_equal(ready,ref_ready) or not np.array_equal(ok[:,~POST],control[:,~POST])
            or not np.array_equal(signal[:,~POST],stable[:,~POST])
            or not np.array_equal(err[:,~POST],original[:,~POST],equal_nan=True)):
        raise ValueError('before-change results differ')
    pre=signal[:,~POST].any(1)
    post=signal[:,POST]
    before=stable[:,POST]
    opportunity=(ok[:,POST]&control[:,POST]).any(1)
    quiet=~pre&~before.any(1)&opportunity
    novel=post.any(1)&quiet
    position=err[:,POST,0]
    ref=original[:,POST,0]
    valid=np.isfinite(position)
    common=valid&np.isfinite(ref)
    prior_alarm=np.logical_or.accumulate(signal,axis=1)[:,POST]
    def n(x):
        return int(x.sum())
    def mean(x):
        return round(float(np.abs(x).mean()),6) if x.size else None
    return dict(recordings=len(group),no_calibration=n(~ready),usable=n(ok[:,POST].any(1)),
        score_checks=n(ok[:,POST]),early=n(pre),late=n(post.any(1)&~pre),any_warning=n(signal.any(1)),
        matched_opportunity=n(opportunity),quiet_control=n(quiet),new_warning=n(novel),
        delayed_without_warning=n(quiet&~post.any(1)),control_warning=n(stable.any(1)),
        median_new_s=round(float(np.median(post[novel].argmax(1))*.1),4) if novel.any() else None,
        scheduled=position.size,positions=n(valid),within5=n(position<5.),large=n(position>=20.),
        large_unwarned=n((position>=20.)&~prior_alarm),large_quiet=n((position>=20.)&quiet[:,None]),
        large_quiet_unwarned=n((position>=20.)&quiet[:,None]&~prior_alarm),
        paired=n(common),lost=n(np.isfinite(ref)&~valid),gained=n(~np.isfinite(ref)&valid),
        prior_m=mean(ref[common]),paired_m=mean(position[common]),
        height_m=mean(err[:,POST,2][common]),speed_mps=mean(err[:,POST,6][common]),
        harm5=n(position-ref>=5.),help5=n(ref-position>=5.))


def collect(db):
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if meta['study']!='pixel_warning_study_v1' or meta['settings']['scores']!=list(FIELDS):
        raise ValueError('different method')
    subsets={}
    for i,rig,p,sky in db.execute('SELECT id,rig,profile,sky FROM takes ORDER BY id'):
        for s in ('all',sky):
            subsets.setdefault((rig,p,s),[]).append(i-1)
    for method in POINTS:
        for mode in LEVELS:
            for rule in RULES:
                for delay in DELAYS:
                    x=arrays(db,method,mode,rule,delay)
                    if not delay:
                        control=x
                    for (rig,p,sky),indices in subsets.items():
                        yield dict(rig=rig,profile=p,sky=sky,landmark=method,scale=mode,rule=rule,
                                   delay_slots=delay,**measure(control,x,indices))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    with read(a.source) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
