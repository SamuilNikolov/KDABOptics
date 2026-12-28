"""Full-pass calibration errors, persistent radio shifts and absolute versus change tests."""
import argparse
from collections import Counter,defaultdict
from copy import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import zlib

import numpy as np

from .absolute_gap import estimate
from .age_provenance import compare
from .age_provenance_trials import histories
from .camera_geometry_replay import perturb
from .fixed_mount import check
from .moving_audit import px,replay,selected,optics,coverage,table,Q
from .pose_confounds import refit
from .survey_trials import survey
from .survey_gate import verify
from .timing_hints import median

# Error in B's baseline length, heading and the origin of both cameras.
CAMERAS={'nominal':(0.,0.,0.),'short':(-.5,0.,0.),'long':(.5,0.,0.),
         'left':(0.,-.02,0.),'right':(0.,.02,0.),
         'fine':(-.05,-.002,0.),'mixed':(.5,.02,0.),'origin':(0.,0.,40.)}
FRACTIONS=(0.,.5,.9,1.)
FAULTS=(('none',0),('step',-40),('step',40),
        ('full',-120),('full',-40),('full',40),('full',120))


def adjust(lenses,axis,case,fraction=1.):
    """Use the same camera error before acquisition and for every subsequent fit."""
    d,y,o=CAMERAS[case]
    if not 0.<=fraction<=1.:
        raise ValueError('invalid shared fraction')
    a,b=(copy(l) for l in lenses)
    if not fraction:
        return a,b
    if d:
        a,b=perturb(a,b,axis,'spacing_m',np.sign(d),factor=abs(d)*fraction)
    if y:
        a,b=perturb(a,b,axis,'yaw_deg',.02*np.sign(y),factor=abs(y)*fraction/.02)
    if o:
        a.eye=a.eye+axis*o*fraction
        b.eye=b.eye+axis*o*fraction
    return a,b


def controls(lenses,axis,case,seed):
    """Two independent epochs of control marks. The common error is a rigid frame error."""
    current=adjust(lenses,axis,case)
    for share in FRACTIONS:
        observed=adjust(lenses,axis,case,share)
        pixels=[]
        mounted=[]
        for idx,(truth,reported,frame) in enumerate(zip(lenses,current,observed)):
            for epoch in range(2):
                draw=(seed+idx+2*epoch)%(2**32)
                _,(xyz,uv)=survey(truth,draw,0.,0.)
                # Re-express world coordinates in the external survey frame.
                # At full sharing a camera and its marks preserve their projections.
                xyz=frame.eye+(xyz-truth.eye)@truth.R.T@frame.R
                rng=np.random.default_rng(draw^0x7473CF)
                z=rng.normal(size=3)
                noise=.03*z/np.linalg.norm(z)*rng.random()**(1./3.)
                record=dict(enu=frame.eye+noise,radius_m=.03)
                no_mount=verify(reported,xyz,uv)
                joint=check(reported,(xyz,uv),record,.10)
                pixels.append(no_mount.ok)
                mounted.append(joint.action=='accept')
        yield share,all(pixels),all(mounted)


def instruments(t,q,age):
    """Generate independent timing channels. No flight geometry enters the tag noise."""
    rng=np.random.default_rng(40251)
    offset=rng.uniform(-.020,.020,(len(t),1))
    return Q[q]-t+offset,age+rng.uniform(-.050,.050,t.shape)


def observations(est,actor,pos,axis):
    t,q,keep,_,noise,_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    age,tags,_=histories(len(t))['jitter']
    point=pos((t-age).ravel()).reshape(noise.shape)+noise
    x,bad,_=est
    state=x[q]
    speed=state[:,:,1]@axis
    active=keep&np.isfinite(state).all(axis=(2,3))&(speed>=8.)
    wrong=(active&bad[q]).any(-1)
    residual=(point-state[:,:,0])@axis
    # Known only to the scorer and simulated timing instruments.
    true_elapsed=Q[q]-t+age
    frame_time,age_reading=instruments(t,q,age)
    paired=frame_time+age_reading
    channels={'unlinked':(-.55,1.35),
              'camera':(frame_time-.020,frame_time+.820),
              'paired':(paired-.070,paired+.070)}
    for lo,hi in channels.values():
        if (true_elapsed<lo-1.e-8).any() or (true_elapsed>hi+1.e-8).any():
            raise ValueError('synthetic timing bound violated')
    # Score localization at the actual image epoch, independently of the radio.
    exact=pos(Q)
    miss=np.abs((x[:,0]-exact)@axis)[q]
    far=median(miss,active&(t>8.))>20.
    return t,active,speed,residual,tags,channels,wrong,far


def comparisons(draw):
    t,active,speed,residual,tags,channels,wrong,far=draw
    for kind,shift in FAULTS:
        error=residual+np.where((t>8.)|(kind=='full'),shift,0.)
        change=compare(error,speed,t,active,tags)
        yield (kind,shift,'change'),change
        for name,(lo,hi) in channels.items():
            pair=estimate(error,speed,t,active,lo,hi)
            yield (kind,shift,name),pair.late
            if name=='paired':
                yield (kind,shift,'sustained'),pair.sustained()
                yield (kind,shift,'padded'),estimate(error,speed,t,active,lo,hi,padding_m=10.).late


def score(result,wrong,far,shift):
    labels=result.classify()
    ok=result.eligible&~wrong
    inside=ok&labels['inside']
    alerts=ok&(labels['ahead']|labels['behind'])
    precise=ok&(result.lower>=shift-10.)&(result.upper<=shift+10.)
    return Counter(takes=1,trials=len(ok),supported=int(ok.sum()),missing=int((~result.eligible).sum()),
                   unsupported=int((result.eligible&wrong).sum()),takes_supported=int(ok.any()),
                   takes_alerted=int(alerts.any()),large_error=int((ok&far).sum()),
                   large_inside=int((inside&far).sum()),precise_late=int(precise.sum()),
                   **{label:int((val&ok).sum()) for label,val in labels.items() if label!='missing'})


def study(path,stopped):
    if not (path/'complete').is_file():
        raise ValueError('incomplete take')
    live=(path/'live.json').is_file()
    data=json.loads((path/('live.json' if live else 'motion.json')).read_text())
    mode='simultaneous' if live else 'registered'
    group,log=replay(data)
    shot=path.name.split('_')[0]
    if data['summary']['shot']!=shot or (not live and data['summary']['mode']!='registered'):
        raise ValueError('capture mismatch')
    fleet,start,actor,point,_=px.reference(shot)
    axis=px.pair.basis()[0]
    def pos(t):
        return point(start+t)
    ref=selected(group,log,fleet,start,actor)
    seed=zlib.crc32(f'400/{mode}/{path.name}'.encode())
    for case in CAMERAS:
        if stopped():
            raise InterruptedError('stopped')
        if case=='nominal':
            est=ref
        else:
            altered=adjust(group.lenses,axis,case)
            track,traces=refit(data,altered,altered,0)
            audit=copy(track)
            audit.lenses=group.lenses
            est=selected(audit,traces,fleet,start,actor)
        draw=observations(est,actor,pos,axis)
        records={k:score(result,*draw[-2:],k[1]) for k,result in comparisons(draw)}
        checks=list(controls(group.lenses,axis,case,seed))
        yield (mode,case),optics(est,actor,pos,axis,ref),records,checks


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('prefix',type=Path)
    p.add_argument('takes',type=Path,nargs='+')
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    args=p.parse_args()
    files=[args.prefix.with_name(args.prefix.name+'_'+kind+'.csv') for kind in ('optics','radio','survey')]
    if (any(f.exists() for f in files) or len({p.resolve() for p in args.takes})!=len(args.takes)
            or (args.until is not None and args.until.tzinfo is None)):
        p.error('need new outputs, distinct captures and a UTC offset for any deadline')
    def stopped():
        return (any((d/'STOP').exists() for d in [args.prefix.parent,*args.stop_dir])
                or (args.until is not None and datetime.now(timezone.utc)>=args.until))
    eyes=defaultdict(list)
    radio=defaultdict(Counter)
    gates=defaultdict(Counter)
    for i,path in enumerate(args.takes):
        for k,opt,records,checks in study(path,stopped):
            eyes[k].append(opt)
            for key,row in records.items():
                radio[(*k,*key)].update(row)
            for share,pix,both in checks:
                for label,ok in [('pixels',pix),('mount',both)]:
                    base=records['none',0,'paired']
                    def accepted(x):
                        return x if ok else 0
                    gates[(*k,share,label)].update(
                        takes=1,accepted=int(ok),epochs=opt[0]['epochs'],
                        positions=accepted(opt[0]['supported']),outside20=accepted(opt[0]['outside20']),
                        trials=base['trials'],supported=accepted(base['supported']),
                        false=accepted(base['ahead']+base['behind']),inside=accepted(base['inside']),
                        unresolved=accepted(base['unresolved']),
                        negative40=accepted(records['full',-40,'paired']['behind']),
                        positive40=accepted(records['full',40,'paired']['ahead']))
        print(i+1,'/',len(args.takes),flush=True)
    cols=['capture','camera']
    table(files[0],cols,{k:coverage(v) for k,v in eyes.items()})
    table(files[1],[*cols,'onset','shift_m','method'],radio)
    table(files[2],[*cols,'shared','check'],gates)


if __name__=='__main__':
    main()
