"""Separate signed displacement error sources on paired KDAB histories."""
from collections import defaultdict
from math import isfinite
from statistics import median

COMPONENTS=('position','speed','report','clock','motion')
RULES=('paired',*('omit_'+k for k in COMPONENTS),'perfect_time','held_out')
OFFSETS=(15,20,25,30,35,40)


def components(r,axis):
    """Account for the measured zero-control midpoint at a single exposure."""
    v=r['optical_forward_mps']
    truth=r['age_true_s']+r['exposure_minus_snapshot_s']
    measured=r['frame_reading_s']+r['age_reading_s']
    if abs(measured-truth)>.07000001 or v<8:
        raise ValueError('unexpected timing envelope or speed')
    center=r['report_minus_image_m']+v*measured
    pos=-r['along_error_m']
    speed=r['along_speed_error_mps']*truth
    noise=sum(r['noise_'+key+'_m']*a for key,a in zip('enu',axis,strict=True))
    clock=v*(measured-truth)
    # After subtracting addends, what remains includes the difference between
    # propagated tangent motion and the true trajectory over the time gap.
    motion=center-(pos+speed+noise+clock)
    values=(center,.070*v,pos,speed,noise,clock,motion)
    if not all(isfinite(x) for x in values):
        raise ValueError('nonfinite observation')
    return values


def summarize(items,rule):
    """Analyze conditional counterfactuals with the original eligibility masks."""
    if rule not in RULES or rule=='held_out' or len(items)<3:
        raise ValueError('unknown rule or insufficient support')
    low=[]
    high=[]
    for center,radius,*pieces in items:
        if rule.startswith('omit_'):
            center-=pieces[COMPONENTS.index(rule[5:])]
        if rule=='perfect_time':
            center-=pieces[3]
            radius=0.
        low.append(center-radius)
        high.append(center+radius)
    return median(low),median(high)


def training_offset(rows,profile,excluded_seed,held_half):
    """Equal nesting by recording, passage and aircraft. Calibration draws are disjoint."""
    if held_half not in (0,1):
        raise ValueError('bad fold')
    sources=defaultdict(list)
    for model,seed,passage,take,draw,center in rows:
        if model==profile and seed!=excluded_seed and draw//128!=held_half:
            sources[seed,passage,take].append(center)
    passages=defaultdict(list)
    for (seed,passage,_),scores in sources.items():
        passages[seed,passage].append(median(scores))
    groups=defaultdict(list)
    for (seed,_),values in passages.items():
        groups[seed].append(median(values))
    if len(groups)<2:
        raise ValueError('cannot calibrate without separate sources')
    return (median(median(v) for v in groups.values()),len(groups),len(passages),
            len(sources),sum(map(len,sources.values())))
