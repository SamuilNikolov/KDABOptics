"""Controlled zoom of the second image before running the frozen detector again."""
import argparse
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

from .fixed_controls import sufficient,wait_for_memory

SHOTS=('twin42','twin62','crossing','raised','trainer')
SKIES=('cold-front','sunset','high-noon')
MODES=('reported','blind','stale')


def magnification(slot):
    """Two smooth 3 s ramps. No feedback from the detector or aircraft."""
    if type(slot)!=int or not 0<=slot<480:
        raise ValueError('invalid exposure')
    t=slot/30.
    u=max(0.,min(1.,(t-3.)/3.,(13.-t)/3.))
    return 1.+.25*u*u*(3.-2.*u)


def plan():
    for i,sky in enumerate(SKIES):
        for j,shot in enumerate(SHOTS):
            m=(i+j)%3
            for mode in MODES[m:]+MODES[:m]:
                yield shot,sky,mode


def warp(center,ratio):
    import numpy as np
    if not 1<=ratio<=1.25:
        raise ValueError('zoom outside experiment')
    x,y=center
    return np.array([[ratio,0.,x*(1.-ratio)],[0.,ratio,y*(1.-ratio)],[0.,0.,1.]])


def rerun(base,old,mode,stop):
    import cv2
    from .moving_replay import Eye
    if mode not in MODES:
        raise ValueError('unknown zoom mode')
    b=Eye(base/'1','guarded','registered' if mode=='blind' else 'trim')
    if (old['summary']['profile']!=b.tracker.name or old['summary']['mode']!='trim'
            or old['cameras']['cam1']!=b.meta['cameras']['cam0']):
        raise ValueError('unmatched camera B')
    nominal=b.nominal.copy()
    samples=[]
    requested={r['slot']:r for r in old['samples']}
    for s,image in b.reader:
        if s not in requested:
            continue
        if len(samples)%10==0:
            stop()
        ref=requested[s]
        scale=magnification(s)
        h=warp(b.lens.center,scale)
        if scale!=1.:
            image=cv2.warpPerspective(image,h,(b.lens.w,b.lens.h),flags=cv2.INTER_LINEAR)
        # Do not give the injected matrix or scale to image registration.
        start=perf_counter()
        if mode=='reported':
            b.nominal=h@nominal
        right,available,prep,infer=b.detect(s,image)
        cost=perf_counter()-start
        samples.append(dict(slot=s,available=available,views=[ref['views'][0],right],
                        zoom=scale,seconds_b=[prep,infer,cost]))
    if [r['slot'] for r in samples]!=list(requested):
        raise ValueError('changed schedule')
    summary=dict(old['summary'],mode=mode,group=False,epochs=[old['summary']['epochs'][0],b.tracker.epochs])
    return dict(summary=summary,cameras=old['cameras'],samples=samples)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('fixed','original','new','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--limit',type=int,default=45)
    a=p.parse_args()
    if a.until.tzinfo is None or not 1<=a.limit<=45:
        p.error('bounded number of runs and UTC offset required')
    def stopped():
        return (any((d/'STOP').exists() for d in [a.output,a.output.parent,*a.stop_dir])
               or datetime.now(timezone.utc)>=a.until)
    def stop():
        if stopped() or shutil.disk_usage(a.output.parent).free<17*1024**3:
            raise InterruptedError('stop, deadline or disk reserve')
        wait_for_memory(448,stopped)
    stop()
    wait_for_memory(1024,stopped)
    import cv2
    from .paired_models import fingerprint,image_signature
    from .reserve_protocol import digest,identifier,write_once
    cv2.setNumThreads(1)
    control=json.loads((a.fixed/'manifest.json').read_text())
    tag=identifier(control)
    if control['study']!='fixed_controls_v1' or control['config']!=fingerprint():
        raise ValueError('weights, backend or implementation changed')
    folders={}
    for n,(shot,sky,mode) in enumerate(control['plan'],1):
        if mode!='trim' or shot not in SHOTS or sky not in SKIES:
            continue
        folder=a.fixed/f'job{n:03}'
        prior=json.loads((folder/'complete.json').read_text())
        if (prior['job']!=n or prior['plan']!=tag or prior['first_eye_differences']
                or prior['trace']!=digest(folder/'motion.json')):
            raise ValueError('wrong baseline')
        folders[shot,sky]=dict(info=prior,base=folder)
    conditions=list(plan())
    manifest=dict(study='digital_zoom_v1',settings=control['config'],plan=conditions,
          fixed=tag,controls=[v['info'] for v in folders.values()],code=digest(Path(__file__)))
    fingerprint_id=identifier(manifest)
    a.output.mkdir(exist_ok=True)
    config=a.output/'manifest.json'
    if config.exists():
        if identifier(json.loads(config.read_text()))!=fingerprint_id:
            raise ValueError('different plan or implementation')
    else:
        write_once(config,manifest)
    launched=0
    for n,(shot,sky,mode) in enumerate(conditions,1):
        stop()
        control=folders[shot,sky]
        info=control['info']
        dst=a.output/f'job{n:03}'
        if dst.exists():
            stamp=json.loads((dst/'complete.json').read_text())
            if (stamp['plan']!=fingerprint_id or stamp['job']!=n or stamp['control']!=info
                    or stamp['trace']!=digest(dst/'motion.json')):
                raise ValueError('altered output')
            continue
        if launched>=a.limit:
            break
        wait_for_memory(640,stopped)
        if datetime.now(timezone.utc)+timedelta(seconds=90)>=a.until:
            break
        run=getattr(a,info['cohort'])/f'{shot}_{sky}_1'
        trace=control['base']/'motion.json'
        def check():
            stop()
            if image_signature(run)!=info['source'] or digest(trace)!=info['trace']:
                raise ValueError('unmatched input')
        check()
        start=datetime.now(timezone.utc).isoformat()
        result=rerun(run,json.loads(trace.read_bytes()),mode,stop)
        check()
        with TemporaryDirectory(dir=a.output) as tmp:
            stage=Path(tmp)/'stage'
            stage.mkdir()
            with (stage/'motion.json').open('x') as f:
                json.dump(result,f,separators=(',',':'),allow_nan=False)
            write_once(stage/'complete.json',dict(plan=fingerprint_id,job=n,control=info,
                       trace=digest(stage/'motion.json'),start_utc=start))
            stop()
            stage.rename(dst)
        launched+=1
        print('Finished',n,'of',len(conditions),shot,sky,mode,flush=True)


if __name__=='__main__':
    main()
