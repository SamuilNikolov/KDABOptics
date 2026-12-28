"""Build a local, paired analysis database from existing nominal camera replays."""
import argparse
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
import sqlite3

import numpy as np

from .absolute_clock import bounds
from .absolute_gap import estimate
from .age_provenance_trials import histories
from .analysis_store import add_field,create,encode,insert
from .moving_audit import px,Q,replay,selected
from .persistent_trials import observations,comparisons,instruments,FAULTS

METHODS=('change','unlinked','camera','paired','sustained','padded','withhold')


def status(ok,bad):
    return 'missing' if not ok else 'unsupported' if bad else 'supported'


def optional(value):
    return float(value) if np.isfinite(value) else None


def states(take,est,pos,axis):
    x,bad,labels=est
    ground=pos(Q)
    velocity=(pos(Q+.05)-pos(Q-.05))/.1
    for i,(p,v) in enumerate(x):
        valid=np.isfinite(x[i]).all()
        diff=p-ground[i]
        errors=[diff@axis,np.linalg.norm(diff[:2]),diff[2],(v-velocity[i])@axis]
        values=[*ground[i],*velocity[i],*p,*v,*errors]
        yield (take,i,float(Q[i]),status(valid,bad[i]),labels[i],*map(optional,values))


def packets(take,draw,est,actor):
    t,active,speed,residual,tags=draw[:5]
    x,bad,_=est
    _,q,keep,_,noise,_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    age=histories(len(t))['jitter'][0]
    frame,reading=instruments(t,q,age)
    finite=np.isfinite(x).all(axis=(1,2))
    for i,j in np.ndindex(t.shape):
        tick=int(q[i,j])
        reason=('dropped' if not keep[i,j] else 'missing' if not finite[tick] else
                'slow' if not active[i,j] else 'unsupported' if bad[tick] else 'usable')
        values=[age[i,j],Q[tick]-t[i,j],frame[i,j],reading[i,j],tags.age[i,j],
                *noise[i,j],residual[i,j],speed[i,j]]
        yield (take,i,j,tick,float(t[i,j]),int(keep[i,j]),reason,*map(optional,values))


def outcomes(take,draw,actor):
    t,active,speed,residual,_,_,wrong,_=draw
    _,q,keep,*_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    age=histories(len(t))['jitter'][0]
    frame,reading=instruments(t,q,age)
    timing=bounds(frame,.020,reading,.050,keep,max_age_s=.8)
    if timing.conflict.any() or not np.array_equal(keep,timing.available):
        raise ValueError('nominal instrument calibration changed')
    guard=estimate(residual,speed,t,active,timing.low,timing.high).late
    def serialize(key,e,extra=0.):
        onset,shift,method=key
        decisions=e.classify(extra)
        for i in range(len(t)):
            verdict=next(k for k,v in decisions.items() if v[i])
            if e.eligible[i] and wrong[i]:
                verdict='unsupported'
            known=verdict not in ('missing','unsupported','conflict')
            yield (take,i,method,onset,shift,
                   float(e.lower[i]+extra) if known else None,
                   float(e.upper[i]+extra) if known else None,verdict)
    for key,e in comparisons(draw):
        yield from serialize(key,e)
    for onset,shift in FAULTS:
        yield from serialize((onset,shift,'withhold'),guard,shift)


def capture(db,take,path,axis,*,pair_name=None):
    if not (path/'complete').is_file():
        raise ValueError('incomplete recording')
    live=(path/'live.json').is_file()
    if live==(path/'motion.json').is_file():
        raise ValueError('ambiguous input')
    data=(path/('live.json' if live else 'motion.json')).read_bytes()
    raw=json.loads(data)
    m=raw['summary']
    mode='simultaneous' if live else 'registered'
    shot=m['shot']
    if (not live and m['mode']!='registered') or shot!=(pair_name or path.name).split('_')[0]:
        raise ValueError('wrong capture')
    fleet,start,actor,point,_=px.reference(shot)
    def pos(t):
        return point(start+t)
    est=selected(*replay(raw),fleet,start,actor)
    draw=observations(est,actor,pos,axis)
    settings={k:m.get(k) for k in ('group','ev_shift','edge','cube','epochs','mode')}
    seed=px.pair.replay.source.base.signature(['strip','acquisition_v1_'+actor,31002000])[:16]
    insert(db,'takes',[(take,mode,shot,actor,m['sky'],m['profile'],m['edge'],len(raw['samples']),
                        sha256(data).hexdigest(),encode(raw['cameras']),encode(settings),seed)])
    insert(db,'states',states(take,est,pos,axis))
    insert(db,'observations',packets(take,draw,est,actor))
    insert(db,'outcomes',outcomes(take,draw,actor))


def field(db,manifest):
    """Optional local manifest. All channels must match the same clip timebase."""
    info=json.loads(manifest.read_text(encoding='utf-8-sig'))
    times=np.load(manifest.parent/info['times'],allow_pickle=False)
    channels=[(name,manifest.parent/c['file'],c['frame'],c['time'],c['units'])
              for name,c in info['channels'].items()]
    add_field(db,info['clip'],times-times[0],channels)
    insert(db,'metadata',[('field_manifest_sha256',encode(sha256(manifest.read_bytes()).hexdigest()))])


def metadata(axis):
    here=Path(__file__).parent
    names=('analysis_store','analysis_export','absolute_clock','absolute_gap','moving_audit',
           'persistent_trials','age_provenance','age_provenance_trials','live_group','live_group_audit')
    hashes={k:sha256((here/(k+'.py')).read_bytes()).hexdigest() for k in names}
    return dict(study='nominal_absolute_1hz_v1',python=platform.python_version(),numpy=np.__version__,
                sqlite=sqlite3.sqlite_version,runway_axis_enu=axis.tolist(),methods=METHODS,faults=FAULTS,
                age_seed=374,clock_seed=40251,loss_probability=.15,age_limit_s=.8,band_m=20.,
                model_weight_hash='not recorded in source logs',implementation_sha256=hashes)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('takes',nargs='+',type=Path)
    p.add_argument('--field',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if (a.output.suffix!='.sqlite' or len({x.resolve() for x in a.takes})!=len(a.takes)
            or (a.until is not None and a.until.tzinfo is None)):
        p.error('need a new .sqlite file, distinct takes and an offset on any deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [*a.stop_dir,a.output.parent])
                or (a.until is not None and datetime.now(timezone.utc)>=a.until)):
            raise InterruptedError('stopped')
    axis=px.pair.basis()[0]
    with create(a.output,metadata(axis)) as db:
        for i,path in enumerate(a.takes,1):
            stop()
            capture(db,i,path,axis)
            print(i,'/',len(a.takes),flush=True)
        if a.field:
            stop()
            field(db,a.field)
        stop()


if __name__=='__main__':
    main()
