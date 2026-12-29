"""Controlled digital resampling with rotating optical axes and changing focal length."""
import argparse
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

from .fixed_controls import wait_for_memory
from .scale_replay import inputs

MODES=('oracle','scale_only','similarity')


def order(cells):
    for i,cell in enumerate(cells):
        j=i%len(MODES)
        for mode in MODES[j:]+MODES[:j]:
            yield cell,mode


def projection_change(lens,slot):
    """The renderer alone sees the physical rotation and perturbed focal length."""
    import numpy as np
    from scipy.spatial.transform import Rotation
    from .digital_zoom import magnification
    if slot==0:
        return np.eye(3)
    z=magnification(slot)
    t=slot/30.
    u,v=lens.center
    def pinhole(f):
        return np.array([[u,f,0.],[v,0.,-f],[1.,0.,0.]])
    # Lens frame axes are forward, right, up. Rotation amplitudes are in radians.
    vec=(np.deg2rad(.37)*np.sin(1.71*t),3.5*np.sin(1.13*t)/lens.f,6.*np.sin(.91*t)/lens.f)
    rotation=Rotation.from_rotvec(vec).as_matrix()
    return pinhole(lens.f*z)@rotation@np.linalg.inv(pinhole(lens.f))


def evaluate(base,control,mode,stop):
    import cv2
    from .center_scale import CenterScale,matrix
    from .moving_replay import Eye
    from .scale_similarity import Similarity
    from .scale_challenge import errors
    if mode not in MODES:
        raise ValueError('unknown method')
    eye=Eye(base/'1','guarded','trim')
    nominal=eye.nominal.copy()
    if (control['summary']['mode']!='trim' or control['summary']['profile']!=eye.tracker.name
            or control['cameras']['cam1']!=eye.meta['cameras']['cam0']):
        raise ValueError('wrong baseline')
    expected={r['slot']:r for r in control['samples']}
    samples=[]
    solver=None
    for s,image in eye.reader:
        if s not in expected:
            continue
        if len(samples)%10==0:
            stop()
        h=projection_change(eye.lens,s)
        size=(eye.lens.w,eye.lens.h)
        if s:
            image=cv2.warpPerspective(image,h,size,flags=cv2.INTER_LINEAR)
        start=perf_counter()
        if mode=='oracle':
            transform,reason=h,'reported'
        else:
            gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            if solver is None:
                if s:
                    raise ValueError('missing first image')
                cls=CenterScale if mode=='scale_only' else Similarity
                solver=cls(gray,eye.lens.center)
            if mode=='scale_only':
                result=solver.measure(gray)
                transform=matrix(eye.lens.center,result.scale) if result.scale is not None else None
                reason=result.status
            else:
                result=solver.estimate(gray)
                transform,reason=result.transform,result.reason
        if transform is not None:
            eye.nominal=transform@nominal
        registered=perf_counter()
        right,available,prep,infer=eye.detect(s,image) if transform is not None else ([],False,0.,0.)
        total=perf_counter()-start
        worst,rms=errors(h,transform,size) if transform is not None else (None,None)
        samples.append(dict(slot=s,available=available,views=[expected[s]['views'][0],right],
            status=reason,applied=h.tolist(),estimate=None if transform is None else transform.tolist(),
            max_px=worst,rms_px=rms,registration_s=registered-start,
            seconds_b=[registered-start+prep,infer,total]))
    if [r['slot'] for r in samples]!=list(expected):
        raise ValueError('different exposures')
    summary=dict(control['summary'],mode=mode,group=False,
                 epochs=[control['summary']['epochs'][0],eye.tracker.epochs])
    return dict(summary=summary,cameras=control['cameras'],samples=samples)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent','fixed','original','new','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.until.tzinfo is None:
        p.error('deadline needs UTC offset')
    def halted():
        return (datetime.now(timezone.utc)>=a.until or
                any((d/'STOP').exists() for d in (a.output,a.output.parent,*a.stop_dir)) or
                shutil.disk_usage(a.output.parent).free<17*1024**3)
    def stop():
        if halted():
            raise InterruptedError('stop, disk or deadline')
        wait_for_memory(448,halted)
    stop()
    wait_for_memory(1024,halted)
    import cv2
    from .paired_models import fingerprint,image_signature
    from .reserve_protocol import digest,identifier,write_once
    cv2.setNumThreads(1)
    settings,cells=inputs(a.parent)
    if settings!=fingerprint():
        raise ValueError('detector changed')
    plan=list(order(cells))
    code={k:digest(Path(__file__).with_name(k+'.py')) for k in
          ('scale_replay','digital_zoom','scale_similarity','center_scale','projective_replay','scale_challenge')}
    manifest=dict(study='projective_replay_v1',parent=digest(a.parent),settings=settings,
                  plan=plan,code=code,cv_seed=442)
    tag=identifier(manifest)
    a.output.mkdir(exist_ok=True)
    config=a.output/'manifest.json'
    if config.exists():
        if identifier(json.loads(config.read_bytes()))!=tag:
            raise ValueError('incompatible campaign')
    else:
        write_once(config,manifest)
    for j,(cell,mode) in enumerate(plan,1):
        stop()
        dst=a.output/f'job{j:03}'
        if dst.exists():
            stamp=json.loads((dst/'complete.json').read_bytes())
            if stamp['job']!=j or stamp['plan']!=tag or digest(dst/'motion.json')!=stamp['trace']:
                raise ValueError('changed output')
            continue
        wait_for_memory(640,halted)
        if datetime.now(timezone.utc)+timedelta(seconds=90)>=a.until:
            break
        base=getattr(a,cell['cohort'])/('{config}_{sky}_1'.format(**cell))
        ref=a.fixed/('job%03d'%cell['job'])/'motion.json'
        def verify():
            stop()
            if image_signature(base)!=cell['sha'] or digest(ref)!=cell['trace']:
                raise ValueError('mismatched input')
        verify()
        cv2.setRNGSeed(442)
        start=datetime.now(timezone.utc).isoformat()
        data=evaluate(base,json.loads(ref.read_bytes()),mode,stop)
        verify()
        with TemporaryDirectory(dir=a.output) as tmp:
            stage=Path(tmp)/'stage'
            stage.mkdir()
            with (stage/'motion.json').open('x') as f:
                json.dump(data,f,separators=(',',':'),allow_nan=False)
            write_once(stage/'complete.json',dict(job=j,plan=tag,start_utc=start,
                       trace=digest(stage/'motion.json')))
            stop()
            stage.rename(dst)
        print('Finished',j,'of',len(plan),mode,flush=True)


if __name__=='__main__':
    main()
