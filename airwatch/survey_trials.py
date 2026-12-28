"""Biased calibration, out-of-grid perturbations and independent landmark checks."""
import argparse
from collections import Counter,defaultdict
from copy import copy
from datetime import datetime,timezone
from functools import lru_cache
import json
from pathlib import Path
import zlib

import numpy as np

from optics import Lens
from .camera_geometry_replay import perturb
from .moving_audit import Q,px,selected,optics,coverage,replay,select_motion,table
from .pose_confounds import refit,SETTINGS,SHIFTS,counts,interval,histories,hull
from .resection import solve
from .resection_trials import landmarks
from .survey_gate import decide

# Lens metadata, late pixel offset in the first survey and in the separate controls.
CHALLENGES={'nominal':('nominal',0.,0.),'mixed':('mixed',0.,0.),
            'drift':('drift',0.,0.),'principal':('principal',0.,0.),
            'subpixel':('drift',.75,0.),'mislabeled':('drift',5.,0.),
            'shared':('drift',5.,5.)}


def reports(lenses,axis,setting):
    a,b=lenses
    def change(lens,name,value,factor=1.):
        return perturb(a,lens,axis,name,value,factor=factor)[1]
    if setting=='nominal':
        return b,b
    if setting=='mixed':
        bad=change(b,'yaw_deg',.1,.25)
        bad=change(bad,'zoom_pct',-1.,.75)
        bad=change(bad,'spacing_m',1.,.60)
        return bad,bad
    if setting=='drift':
        return b,change(change(b,'yaw_deg',-.02),'zoom_pct',-1.,.75)
    if setting=='principal':
        shifted=Lens(None,dict(b.spec,principal_px=(b.center+[6.,-4.]).tolist()))
        shifted.R,shifted.eye=b.R,b.eye
        return b,shifted
    raise ValueError('unknown camera test')


def neighbors(a,reported,axis):
    """Small errors around an untrusted center, one parameter at a time."""
    for name,value,start in SETTINGS:
        if name=='nominal':
            yield reported
        else:
            def adjust(b):
                return perturb(a,b,axis,name,value,factor=.10)[1]
            early,late=reported
            yield (early if start else adjust(early)),adjust(late)


def survey(b,seed,fit_bias,witness_bias):
    xyz,uv,mask=landmarks(b,seed,'spread')
    x,y,m=landmarks(b,seed^0xEC40C8C3,'spread')
    return (xyz,uv+[fit_bias,0.],mask),(x[~m],y[~m]+[witness_bias,0.])


def restrict(state,start_ok,end_ok):
    """A missing opening prevents locking. A later veto ends the stream."""
    x,bad,label=(a.copy() for a in state)
    stop=0. if not start_ok else (8. if not end_ok else np.inf)
    x[Q>=stop]=np.nan
    bad[Q>=stop]=False
    label[Q>=stop]=None
    return x,bad,label


def fingerprint(lens):
    return tuple(np.r_[lens.f,lens.R.ravel(),lens.center,lens.eye])


def study(path,stopped,*,neighborhood=True):
    if not (path/'complete').is_file():
        raise ValueError('incomplete take')
    live=(path/'live.json').is_file()
    data=json.loads((path/('live.json' if live else 'motion.json')).read_text())
    mode='simultaneous' if live else 'registered'
    group,traces=replay(data)
    a,b=group.lenses
    shot=path.name.split('_')[0]
    if data['summary']['shot']!=shot or (not live and data['summary']['mode']!='registered'):
        raise ValueError('capture mismatch')
    fleet,start,actor,point,_=px.reference(shot)
    axis=px.pair.basis()[0]
    def pos(t):
        return point(start+t)
    draws=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    t,noise=draws[0],draws[4]
    age=histories(len(t))['jitter'][0]
    points=pos((t-age).ravel()).reshape(noise.shape)+noise
    ref=selected(group,traces,fleet,start,actor)
    ref_radio=interval(ref,points,axis,draws)
    cache={(fingerprint(b),)*2:(select_motion(traces)[0],ref,ref_radio)}
    def evaluate(first,last):
        if stopped():
            raise InterruptedError('stopped')
        # A missing opening never acquires a track. Never use a true camera as fallback.
        if first is None:
            est=restrict(ref,False,False)
            return None,est,interval(est,points,axis,draws)
        earlier=first
        later=last if last is not None else earlier
        tag=(fingerprint(earlier),fingerprint(later))
        if tag not in cache:
            trial,log=refit(data,(a,earlier),(a,later),240)
            key,_=select_motion(log)
            audit=copy(trial)
            audit.lenses=(a,b)
            est=selected(audit,log,fleet,start,actor)
            cache[tag]=key,est,interval(est,points,axis,draws)
        key,est,radio=cache[tag]
        if last is None:
            est=restrict(est,True,False)
            radio=interval(est,points,axis,draws)
        return key,est,radio
    def summarize(pair,actions):
        _,est,result=evaluate(*pair)
        metrics=optics(est,actor,pos,axis,ref)
        for i,period in enumerate(('early','late')):
            for action in ('keep','update','withhold'):
                metrics[0][period+'_'+action]=int(actions[i]==action)
        return metrics,result

    @lru_cache(None)
    def raw(setting):
        reported=reports((a,b),axis,setting)
        if not neighborhood:
            return reported,summarize(reported,['keep']*2),None
        items=[]
        for candidate in neighbors(a,reported,axis):
            key,_,out=evaluate(*candidate)
            items.append((key,*out))
        return reported,summarize(reported,['keep']*2),hull(items)

    for case,(setting,bias,offset) in CHALLENGES.items():
        reported,initial,envelope=raw(setting)
        proposals=[]
        decisions=[]
        for i,rough in enumerate(reported):
            seed=zlib.crc32(f'398/{mode}/{path.name}/{i}'.encode())
            fit,check=survey(b,seed,i*bias,i*offset)
            proposed=solve(rough,*fit,move=True).lens
            proposals.append(proposed)
            decisions.append(decide(rough,proposed,check))
        candidates={'reported':initial,'neighborhood':(None,envelope),
                    'resection':summarize(proposals,['update' if x is not None else 'withhold'
                                                      for x in proposals]),
                    'verified':summarize([d.lens for d in decisions],[d.action for d in decisions])}
        for policy,(metrics,evidence) in candidates.items():
            if evidence is None:
                continue
            yield (mode,case,policy),metrics,evidence,ref_radio


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('prefix',type=Path)
    p.add_argument('takes',type=Path,nargs='+')
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    args=p.parse_args()
    if args.until is not None and args.until.tzinfo is None:
        p.error('deadline needs a UTC offset')
    files=[args.prefix.with_name(args.prefix.name+'_'+kind+'.csv') for kind in ('optics','radio')]
    if any(f.exists() for f in files) or len({path.resolve() for path in args.takes})!=len(args.takes):
        p.error('use a new output prefix and distinct captures')
    def stopped():
        return (any((d/'STOP').exists() for d in [args.prefix.parent,*args.stop_dir])
                or (args.until is not None and datetime.now(timezone.utc)>=args.until))
    eye=defaultdict(list)
    radio=defaultdict(Counter)
    for i,base in enumerate(args.takes):
        for key,metrics,result,ref in study(base,stopped):
            if metrics is not None:
                eye[key].append(metrics)
            for shift in SHIFTS:
                row=counts(result,shift,ref)
                row['takes_supported']=int(row['supported']>0)
                row['takes_alerted']=int(row['ahead']+row['behind']>0)
                row['takes_inside']=int(row['inside']>0)
                radio[(*key,shift)].update(row)
        print(i+1,'/',len(args.takes),flush=True)
    columns=['capture','case','policy']
    table(files[0],columns,{k:coverage(v) for k,v in eye.items()})
    table(files[1],[*columns,'shift_m'],radio)


if __name__=='__main__':
    main()
