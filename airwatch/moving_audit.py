"""Audit moving-camera re-detections, stereo fits and timing-aware radio checks."""
import argparse
from collections import Counter,defaultdict
import csv
import json
from pathlib import Path

import numpy as np

from .age_provenance import compare
from .association_streams import streams,px
from .association_trials import schedules
from .live_delivery import dispatch,select_motion
from .live_group_audit import replay
from .optical_span_trials import sequential

Q=px.pair.replay.QUERIES
STAMPS=np.arange(3.,15.)
IDS=np.rint((STAMPS-Q[0])*10.).astype(int)


def schedule(samples):
    """One 30 Hz input FIFO. Allow service time to spill into subsequent slots."""
    rows=[]
    end=0.
    for r in samples:
        s=r['slot']
        service=r['seconds'][-1]
        if (type(s)!=int or not 0<=s<480 or not service>0. or not np.isfinite(service)
                or (rows and s<=rows[-1][0])):
            raise ValueError('invalid service record')
        start=max(end,s/30.)
        end=start+service
        rows.append((s,s,s/30.,s/30.,start,end))
    return np.asarray(rows,float)


def selected(group,traces,fleet,start,actor):
    """Choose the first single fast-moving candidate. Only the audit gets labels."""
    key,when=select_motion(traces)
    if key is None:
        return (np.full((len(Q),2,3),np.nan),np.zeros(len(Q),bool),
                np.full(len(Q),None,object))
    def support(_,obj):
        def eye(i):
            rows=[(s/30.,r[i]) for s,*r in obj.matches]
            return px.proximity((group.lenses[i],rows,{}),fleet,start,actor)
        return eye(0)&eye(1)
    states,bad=streams(group,traces,support)
    col=list(group.tracks).index(key)
    states=states[:,col]
    bad=bad[:,col]
    slots=np.rint(Q*30).astype(int)
    states[slots<when]=np.nan
    labels=np.array([traces[key].get(s,{}).get('label') for s in slots],object)
    return states,bad,labels


def deadline(est,timing):
    x,bad,labels=est
    ready=np.isfinite(x[:,0,0])
    (pos,vel,_,error),age=dispatch(timing,(x[:,0],x[:,1],ready,bad),'hold100')
    # A type vote belongs to its own paired exposure. Never carry it forward.
    return np.stack((pos,vel),axis=1),error,np.where(age==0.,labels,None)


def optics(est,actor,pos,axis,baseline=None):
    x,bad,label=est
    p,v=x[IDS,0],x[IDS,1]
    available=np.isfinite(p).all(axis=1)
    supported=available&~bad[IDS]
    truth=pos(STAMPS)
    speed=(pos(STAMPS+.05)-pos(STAMPS-.05))/.10
    delta=p-truth
    ds=v-speed
    values=np.stack((delta@axis,np.linalg.norm(delta[:,:2],axis=1),delta[:,2],
                     ds@axis,np.linalg.norm(v[:,:2],axis=1)-np.linalg.norm(speed[:,:2],axis=1)),axis=1)
    valid=values[supported]
    votes=label[IDS][supported]
    ref,invalid,_=est if baseline is None else baseline
    original=ref[IDS,0]
    before=np.isfinite(original).all(axis=1)&~invalid[IDS]
    both=before&supported
    prior=np.abs((original-truth)@axis)>20.
    now=np.abs(values[:,0])>20.
    return Counter(takes=1,epochs=len(IDS),unsupported=int((available&bad[IDS]).sum()),
                   supported=len(valid),missing=int((~available).sum()),
                   voted=sum(r is not None for r in votes),correct=sum(r==actor for r in votes),
                   shared=int(both.sum()),gained=int((supported&~before).sum()),
                   lost=int((before&~supported).sum()),new_outside20=int((both&~prior&now).sum()),
                   recovered20=int((both&prior&~now).sum()),
                   outside20=int((np.abs(valid[:,0])>20).sum())),valid


def radio(est,actor,pos,axis):
    """Matched 1 Hz histories. No simulated position participates in track selection."""
    x,bad,_=est
    t,q,keep,delay,noise,_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    fit=x[q]
    speed=fit[:,:,1]@axis
    use=keep&np.isfinite(fit).all(axis=(2,3))
    wrong=(use&(speed>=8.)&bad[q]).any(axis=1)
    for age,latency,tags in schedules(t,delay):
        point=pos((t-latency).ravel()).reshape(noise.shape)+noise
        difference=(point-fit[:,:,0])@axis
        base=compare(difference,speed,t,use,tags)
        clean=base.eligible&~wrong
        for shift in (0,-120,-40,40,120):
            # Constant late displacement translates both interval endpoints.
            flags=base.classify(shift)
            counts=dict(trials=len(t),missing=int((~base.eligible).sum()),
                        unsupported=int((base.eligible&wrong).sum()),supported=int(clean.sum()),
                        unsupported_alert=int(((flags['ahead']|flags['behind'])&wrong).sum()),
                        precise=int((clean&(base.lower>=-10.)&(base.upper<=10.)).sum()))
            for name in ('ahead','behind','inside','unresolved','conflict'):
                counts[name]=int((flags[name]&clean).sum())
            yield (age,shift),counts


def execute(source,run):
    if not (source/'complete').is_file() or not (run/'complete').is_file() or source.name!=run.name:
        raise ValueError('incomplete or unpaired take')
    data=json.loads((run/'motion.json').read_text())
    m=data['summary']
    profile={'Guarded 811':'guarded','Silhouette':'bundled'}[m['profile']]
    if (run/'complete').read_text()!=m['mode']+'/'+profile:
        raise ValueError('replay metadata does not match completion marker')
    shot,sky,_=source.name.split('_')
    if (m['shot'],m['sky'])!=(shot,sky):
        raise ValueError('mismatched scene')
    samples=data['samples']
    group,traces=replay(data)
    fleet,start,actor,point,_=px.reference(shot)
    axis=px.pair.basis()[0]
    def pos(t):
        return point(t+start)
    moved=selected(group,traces,fleet,start,actor)
    saved=selected(*sequential(source),fleet,start,actor)
    timing=schedule(samples)
    strategies=dict(archive=saved,processed=moved,fifo100=deadline(moved,timing))
    costs=np.asarray([r['seconds'] for r in samples])
    lag=timing[:,-1]-timing[:,2]
    available=np.array([r['available'] for r in samples])
    runtime=np.column_stack((costs,lag,available))
    return m,runtime,{k:(optics(est,actor,pos,axis,saved),dict(radio(est,actor,pos,axis)))
                      for k,est in strategies.items()}


def coverage(rows):
    count=Counter()
    for c,_ in rows:
        count.update(c)
    err=np.abs(np.concatenate([x for _,x in rows]))
    result=dict(count)
    for i,name in enumerate(('along_m','horizontal_m','up_m','along_mps','speed_mps')):
        for q in (50,90):
            result[f'{name}_p{q}']=round(float(np.percentile(err[:,i],q)),3) if len(err) else ''
    return result


def speeds(rows):
    r=np.concatenate(rows)
    result=dict(takes=len(rows),pairs=len(r),rectified=int(r[:,6].sum()),
                service_hz=round(float(1./r[:,4].mean()),2),late100=int((r[:,5]>.1).sum()))
    for i,name in enumerate(('registration','a','b','pairing','service','fifo')):
        for q in (50,95):
            result[f'{name}_ms_p{q}']=round(float(np.percentile(r[:,i]*1000.,q)),3)
    return result


def table(path,keys,items):
    with path.open('x',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        columns=list(next(iter(items.values())))
        writer.writerow([*keys,*columns])
        for k,values in sorted(items.items()):
            writer.writerow([*k,*(values[name] for name in columns)])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('runs',type=Path)
    p.add_argument('prefix',type=Path)
    a=p.parse_args()
    inputs=sorted(a.source.glob('*_1'))
    outputs=[a.prefix.with_name(a.prefix.name+'_'+s+'.csv') for s in ('optics','radio','speed')]
    if not inputs or any(path.exists() for path in outputs):
        p.error('choose a populated source and a new prefix')
    quality=defaultdict(list)
    checks=defaultdict(Counter)
    timing=defaultdict(list)
    methods=set()
    for source in inputs:
        m,runtime,strategies=execute(source,a.runs/source.name)
        methods.add((m['mode'],m['profile']))
        for group in ('all',m['sky'],'path_'+m['shot']):
            timing[group,].append(runtime)
            for rule,(metrics,report) in strategies.items():
                quality[group,rule].append(metrics)
                for (age,shift),counts in report.items():
                    checks[group,rule,age,shift].update(counts)
    if len(methods)!=1:
        raise ValueError('mixed replay settings')
    table(outputs[0],['group','delivery'],{k:coverage(v) for k,v in quality.items()})
    table(outputs[1],['group','delivery','age','shift_m'],checks)
    table(outputs[2],['group'],{k:speeds(v) for k,v in timing.items()})


if __name__=='__main__':
    main()
