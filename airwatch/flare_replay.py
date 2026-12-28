"""Measure stability on repeated image treatments of a local short landing clip."""
import csv
from pathlib import Path

import cv2
import numpy as np

from .flare_ruler import clearance,descent,detect,gauge,reference


def conditions(im,index):
    """Photometric sensitivity only. This does not simulate fully physical weather."""
    yield 'source',im
    yield 'dim',cv2.convertScaleAbs(im,alpha=.6)
    yield 'haze',cv2.convertScaleAbs(im,alpha=.76,beta=40.)
    ramp=np.linspace(0.,1.,960)[None,:,None]
    yield 'warm_ramp',np.clip(.72*im+ramp*[26,43,65],0,255).astype(np.uint8)
    overlay=im.copy()
    rng=np.random.default_rng(40310+index)
    for x,y in rng.integers([0,0],[960,len(im)],size=(160,2)):
        cv2.line(overlay,(x,y),(x-3,y+13),(175,175,175),1,cv2.LINE_AA)
    yield 'streaks',cv2.GaussianBlur(cv2.convertScaleAbs(overlay,alpha=.84,beta=12),(7,7),1.35)


def estimate(offsets,times,approach,rollout):
    """Post-fit audit. Keep raw attempts visible when the sequence is rejected."""
    ids=[*approach,*rollout]
    if (not len(approach) or not len(rollout) or (np.diff(ids)<=0).any()
            or not np.isfinite([times[i] for i in ids]).all()
            or (np.diff([times[i] for i in ids])<=0).any()):
        raise ValueError('need separate and ordered flight and ground intervals')
    ground=[offsets[i] for i in rollout if i in offsets]
    zero=reference(ground)
    gaps={i:clearance(offsets.get(i),zero) for i in approach}
    usable={i:h for i,h in gaps.items() if h is not None}
    fit=descent([times[i] for i in usable],list(usable.values()))
    return len(ground),usable,fit


def audit(images,times,aspects,track,approach,rollout,smoke_time):
    """Inputs are indexed frames, exposure seconds and an external aspect calibration."""
    offsets={}
    for n,i in enumerate([*approach,*rollout]):
        for name,im in conditions(images[i],n):
            for mode,threshold in [('fixed',43),('adaptive',None)]:
                result=detect(im,threshold)
                dest=offsets.setdefault((name,mode),{})
                if result is not None:
                    dest[i]=gauge(result,aspects[i],track)
    _,base,basefit=estimate(offsets['source','fixed'],times,approach,rollout)
    if basefit is None:
        raise ValueError('missing clean comparison')
    for (condition,mode),data in offsets.items():
        anchors,raw,fit=estimate(data,times,approach,rollout)
        common=[abs(raw[i]-base[i]) for i in raw.keys()&base.keys()]
        yield dict(condition=condition,method=mode,frames=len(approach),ground_frames=len(rollout),
                   ground_pairs=anchors,raw_heights=len(raw),common=len(common),
                   median_change_m=round(float(np.median(common)),4) if common else None,
                   accepted=int(fit is not None),
                   descent_mps=round(fit[0],4) if fit else None,
                   zero_minus_smoke_ms=round((fit[1]-smoke_time)*1000.,1) if fit else None,
                   rms_m=round(fit[2],4) if fit else None)


def save(path,rows):
    rows=list(rows)
    with Path(path).open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
