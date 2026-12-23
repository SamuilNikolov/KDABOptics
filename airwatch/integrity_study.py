"""Controlled, in-memory edits to simulated reports, never to the tracker or radio."""
import argparse
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from .geometry import unit
from .integrity import Feed,Integrity
from .recordings import read
from .reserve_protocol import digest,write_once
from .score import table

STARTS = (10,30,55)
DURATION = 20
AXES = dict(right=(2,4,6,8,10,15,25,50,100),up=(2,5,10,25,50),radial=(25,50,100,150,250,500))
WARN = ('angular_mismatch','conditional_range_mismatch')


def scenarios():
    yield 'nominal',0
    for key,values in AXES.items():
        for value in values:
            yield key,value
            yield key,-value
    for key in ('gap','all_gap','swap','common','converge','ramp','lag','noisy'):
        yield key,0


def aligned(data):
    feed = Feed()
    for s in data['samples']:
        for p in s['reports']:
            feed.add(p)
    return [feed.snapshot(s['t']) for s in data['samples']]


def axes(pos,eye):
    ray = unit(pos-eye)
    right = unit(np.cross(ray,[0.,0.,1.]))
    return dict(radial=ray,right=right,up=np.cross(right,ray))


def alter(key,m,base,actor,other,eye,elapsed,previous,noise):
    out = dict(base)
    origin = base[actor]['enu']
    if key=='gap':
        del out[actor]
    elif key=='all_gap':
        return {}
    elif key=='swap':
        out[actor],out[other] = base[other],base[actor]
    elif key=='converge':
        point = (origin+base[other]['enu'])/2
        for k in (actor,other):
            out[k] = dict(base[k],enu=point)
    elif key=='common':
        shift = axes(origin,eye)['right']*25.
        for k in (actor,other):
            out[k] = dict(base[k],enu=base[k]['enu']+shift)
    elif key=='lag':
        out[actor] = dict(previous[actor],t=base[actor]['t'])
    elif key=='noisy':
        out[actor] = dict(base[actor],enu=origin+noise)
    elif key=='ramp':
        out[actor] = dict(base[actor],enu=origin+axes(origin,eye)['right']*elapsed*5.)
    elif key in AXES:
        out[actor] = dict(base[actor],enu=origin+axes(origin,eye)[key]*m)
    elif key!='nominal':
        raise ValueError(key)
    return out


def who(sample,checks):
    # Scoring only. Even a completely wrong historical assignment remains in the output.
    return {a:r for a,r in zip(sample['reference'],checks,strict=True) if a}


def valid(row,key):
    return row.get('report_id')==key


def pair_candidate(base,actor,eye):
    """Select the angularly nearest second report at onset, independent of detection."""
    ray = unit(base[actor]['enu']-eye)
    return min((k for k in base if k!=actor),key=lambda k:np.linalg.norm(unit(base[k]['enu']-eye)-ray))


def percentile(values,q):
    return round(float(np.percentile(values,q)),6) if values else None


def trial(data,reports,noise,start,before,key,m,cold):
    c = Integrity() if cold else deepcopy(before)
    target = data['target']
    eye = np.asarray(data['eye'])
    other = pair_candidate(reports[start],target,eye)
    first = data['samples'][start]
    flags = {}
    shifts,errors = [],[]
    n = linked = unique = competitor = historical = wrong = paired = 0
    for i in range(start,start+DURATION):
        s = data['samples'][i]
        t = s['t']
        elapsed = t-first['t']
        fresh = alter(key,m,reports[i],target,other,eye,elapsed,reports[i-1],noise[i])
        checks,scene = c.frame(t,s['observations'],fresh)
        scores = who(s,checks)
        r = scores.get(target,{})
        ok = valid(r,target)
        both = ok and valid(scores.get(other,{}),other)
        paired += both
        n += bool(r)
        linked += ok
        wrong += any(a['report_id'] and a['report_id']!=ref and
                     (ref==target or a['report_id']==target)
                     for ref,a in zip(s['reference'],checks,strict=True) if ref)
        if ok:
            unique += r['support']=='unique'
            historical += r['support']=='history_only'
            competitor += r['support']=='competing'
            if r['status'] in (*WARN,'report_gap'):
                flags.setdefault(r['status'],round(elapsed,4))
            if r['status'] in WARN and key in AXES:
                res = r['residual']
                estimate = (res['report_right_m'] if key=='right' else
                            res['report_up_m'] if key=='up' else
                            -res['range_m'] if 'range_m' in res else None)
                if estimate is not None:
                    shifts.append(estimate)
                    errors.append(abs(estimate-m))
        if scene['status'] in ('set_mismatch','identity_conflict'):
            flags.setdefault(scene['status'],round(elapsed,4))
            if both:
                flags.setdefault('pair_'+scene['status'],round(elapsed,4))
        if ok and r['status']=='ambiguous':
            flags.setdefault('ambiguity',round(elapsed,4))
    return dict(target=target,other=other,start=start,mode='cold' if cold else 'prior',
                change=key,offset_m=m,range_m=round(first['range_m'],2),aspect_deg=round(first['aspect_deg'],3),
                ticks=DURATION,observed=n,linked=linked,unique=unique,history=historical,
                contested=competitor,wrong_link=wrong,pair_link=paired,
                estimate_m=percentile(shifts,50),error_m=percentile(errors,50),
                **{k+'_s':flags.get(k) for k in (*WARN,'report_gap','ambiguity','set_mismatch',
                                               'identity_conflict','pair_set_mismatch','pair_identity_conflict')})


def evaluate(data):
    reports = aligned(data)
    samples = data['samples']
    if any(len(p)!=5 for p in reports):
        raise ValueError('expected complete simulated report sets')
    normal = Integrity()
    rows,nominal = [],[]
    noise = np.random.default_rng(830).normal(0,3,(len(samples),3))
    for i,s in enumerate(samples):
        if i in STARTS:
            for key,m in scenarios():
                for cold in (False,True):
                    rows.append(trial(data,reports,noise,i,normal,key,m,cold))
        begin = perf_counter()
        checks,scene = normal.frame(s['t'],s['observations'],reports[i])
        duration = (perf_counter()-begin)*1000.
        links = who(s,checks)
        for k in s['projected']:
            r = links.get(k,{})
            ok = valid(r,k)
            nominal.append(dict(tick=i,role='primary' if k==data['target'] else 'secondary',
                                ref=k,status=r.get('status','missing_track'),observed=bool(r),linked=ok,
                                wrong=bool(r.get('report_id') and not ok),
                                scene=scene['status'],step_ms=round(duration,6) if k==data['target'] else None,
                                **(r.get('residual',{}) if ok else {})))
    return rows,nominal


def run(folder,out):
    if out.exists():
        raise FileExistsError(out)
    meta = read(folder/'manifest.json')
    rows,nominal = [],[]
    for name,checksum in sorted(meta['clips'].items()):
        if digest(folder/name)!=checksum:
            raise ValueError('modified input')
        data = read(folder/name)
        info = {k:data[k] for k in ('group','actor','phase')}
        a,b = evaluate(data)
        rows.extend(dict(**info,**r) for r in a)
        nominal.extend(dict(**info,**r) for r in b)
        print(name,len(rows),flush=True)
    with TemporaryDirectory(dir=out.parent) as work:
        dest = Path(work)/'report'
        dest.mkdir()
        table(dest/'trials.csv',rows)
        table(dest/'baseline.csv',nominal)
        write_once(dest/'receipt.json',dict(inputs=meta,code={n:digest(Path(__file__).with_name(n+'.py'))
                   for n in ('integrity','integrity_study','optical_velocity','compare')},
                   results={f.name:digest(f) for f in dest.glob('*.csv')}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    run(a.data,a.out)
