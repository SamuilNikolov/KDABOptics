"""Does a camera error survive the two-window test? Use original detection coordinates."""
import argparse
from collections import defaultdict,Counter
from copy import copy
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .age_provenance import compare
from .age_provenance_trials import histories
from .camera_geometry_replay import perturb
from .live_group import GroupTracker
from .moving_audit import px,replay,select_motion,selected,optics,coverage,table
from .timing_hints import Evidence

SETTINGS=(('nominal',0.,0),)+tuple(
    (name,sign*value,start)
    for name,value in (('yaw_deg',.02),('zoom_pct',1.),('spacing_m',1.))
    for sign in (-1,1)
    for start in ((0,) if name=='spacing_m' else (0,240)))
SHIFTS=(-120,-40,0,40,120)
SCALES=(.1,.25,.5,1.)


def refit(data,lenses,changed,switch):
    """Keep prior points and locks across a step in the calibration at 8 s."""
    group=GroupTracker(*lenses)
    traces={}
    for r in data['samples']:
        s=r['slot']
        if s>=switch:
            group.lenses=changed
            for obj in group.tracks.values():
                obj.lenses=changed
        for out in group.step(s,*r['views']):
            traces.setdefault(out['key'],{})[s]=out
    return group,traces


def interval(est,points,axis,draws):
    t,q,keep=draws[:3]
    _,tags,_=histories(len(t))['jitter']
    x,bad,_=est
    y=x[q]
    v=y[:,:,1]@axis
    ok=keep&np.isfinite(y).all(axis=(2,3))
    gap=(points-y[:,:,0])@axis
    result=compare(gap,v,t,ok,tags)
    mismatch=(ok&(v>=8.)&bad[q]).any(-1)
    return result,mismatch


def hull(items):
    """Require the same key and a complete finite interval for each scenario."""
    if not items:
        raise ValueError('empty uncertainty set')
    keys,intervals,errors=zip(*items)
    ok=np.logical_and.reduce([r.eligible&np.isfinite(r.lower)&np.isfinite(r.upper) for r in intervals])
    if keys[0] is None or any(k!=keys[0] for k in keys):
        ok[:]=False
    lo=np.minimum.reduce([r.lower for r in intervals])
    hi=np.maximum.reduce([r.upper for r in intervals])
    return Evidence(np.where(ok,lo,np.nan),np.where(ok,hi,np.nan),ok),np.logical_or.reduce(errors)


def counts(data,shift,base):
    result,wrong=data
    good=result.eligible&~wrong
    keep=base[0].eligible&~base[1]&good
    flags=result.classify(shift)
    empty=base[0].classify()
    clear=keep&empty['inside']
    return Counter(takes=1,trials=len(good),supported=int(good.sum()),shared=int(keep.sum()),
                   unsupported=int((result.eligible&wrong).sum()),missing=int((~result.eligible).sum()),
                   alerts_on_nominal_clear=int((clear&(flags['ahead']|flags['behind'])).sum()),
                   **{name:int((good&flags[name]).sum())
                      for name in ('ahead','behind','inside','unresolved','conflict')})


def study(path,stopped,precision=False):
    if not (path/'complete').is_file():
        raise ValueError('incomplete take')
    live=(path/'live.json').is_file()
    data=json.loads((path/('live.json' if live else 'motion.json')).read_text())
    capture='simultaneous' if live else 'registered'
    original,traces=replay(data)
    shot=path.name.split('_')[0]
    if (data['summary']['shot']!=shot or (not live and data['summary']['mode']!='registered')):
        raise ValueError('wrong capture details')
    lenses=original.lenses
    fleet,start,actor,point,_=px.reference(shot)
    axis=px.pair.basis()[0]
    def pos(t):
        return point(start+t)
    draws=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    t,noise=draws[0],draws[4]
    age=histories(len(t))['jitter'][0]
    points=pos((t-age).ravel()).reshape(noise.shape)+noise
    items=[]
    locked=None
    scales=SCALES if precision else (1.,)
    grid=[(1.,*SETTINGS[0])]+[(s,*case) for s in scales for case in SETTINGS[1:]]
    for factor,case,value,switch in grid:
        if stopped():
            raise InterruptedError('stopped')
        if case=='nominal':
            group=original
        else:
            changed=perturb(*lenses,axis,case,value,factor=factor)
            group,traces=refit(data,lenses,changed,switch)
        key,_=select_motion(traces)
        # Audit pixel support in the original sensor coordinates only.
        audit=copy(group)
        audit.lenses=lenses
        est=selected(audit,traces,fleet,start,actor)
        if case=='nominal':
            locked=key
            ref=est
        if switch and key!=locked:
            raise ValueError('late calibration step changed an earlier lock')
        metrics=optics(est,actor,pos,axis,ref)
        metrics[0]['key_changed']=int(key!=locked)
        candidate=interval(est,points,axis,draws)
        items.append((key,*candidate))
        if precision:
            if len(items)==1 or (len(items)-1)%(len(SETTINGS)-1)==0:
                level=0. if len(items)==1 else factor
                yield (capture,level,len(items)),None,hull(items),items[0][1:]
        else:
            yield (capture,case,value,switch//30),metrics,candidate,items[0][1:]
    if not precision:
        yield (capture,'envelope',0.,0),None,hull(items),items[0][1:]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('prefix',type=Path)
    p.add_argument('takes',type=Path,nargs='+')
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--precision',action='store_true',help='nested discrete calibration sets')
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    args=p.parse_args()
    if args.until is not None and args.until.tzinfo is None:
        p.error('deadline needs an offset')
    kinds=('limits',) if args.precision else ('optics','radio')
    files=[args.prefix.with_name(args.prefix.name+'_'+kind+'.csv') for kind in kinds]
    if any(f.exists() for f in files) or len({path.resolve() for path in args.takes})!=len(args.takes):
        p.error('use a new output prefix and distinct input folders')
    def stopped():
        return (any((d/'STOP').exists() for d in [args.prefix.parent,*args.stop_dir])
                or (args.until is not None and datetime.now(timezone.utc)>=args.until))
    eye=defaultdict(list)
    radio=defaultdict(Counter)
    for i,base in enumerate(args.takes):
        for key,metrics,result,ref in study(base,stopped,args.precision):
            if metrics is not None:
                eye[key].append(metrics)
            for shift in SHIFTS:
                row=counts(result,shift,ref)
                if args.precision:
                    row['takes_supported']=int(row['supported']>0)
                    row['takes_alerted']=int(row['ahead']+row['behind']>0)
                    row['takes_inside']=int(row['inside']>0)
                radio[(*key,shift)].update(row)
        print(i+1,'/',len(args.takes),flush=True)
    if args.precision:
        table(files[0],['capture','factor','hypotheses','shift_m'],radio)
        return
    columns=['capture','error','amount','onset_s']
    table(files[0],columns,{k:coverage(v) for k,v in eye.items()})
    table(files[1],[*columns,'shift_m'],radio)


if __name__=='__main__':
    main()
