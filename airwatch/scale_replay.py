"""Re-detect the second eye after independent centered-scale registration."""
import argparse
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter

from .fixed_controls import wait_for_memory


def inputs(path):
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
        if meta['study']!='zoom_audit_v1' or meta['plan']['study']!='digital_zoom_v1':
            raise ValueError('unrecognized experiment')
        db.row_factory=sqlite3.Row
        cells=[dict(r) for r in db.execute("""SELECT * FROM runs JOIN sources USING(sha)
            WHERE mode='trim' ORDER BY config,sky""")]
        if len(cells)!=15 or len({(r['config'],r['sky']) for r in cells})!=15:
            raise ValueError('incomplete experiment')
        return meta['plan']['settings'],cells
    finally:
        db.close()


def evaluate(base,control,stop):
    import cv2
    from .center_scale import CenterScale,matrix
    from .digital_zoom import magnification,warp
    from .moving_replay import Eye
    eye=Eye(base/'1','guarded','trim')
    nominal=eye.nominal.copy()
    if (control['summary']['mode']!='trim' or control['summary']['profile']!=eye.tracker.name
            or control['cameras']['cam1']!=eye.meta['cameras']['cam0']):
        raise ValueError('wrong baseline')
    expected={r['slot']:r for r in control['samples']}
    samples=[]
    solver=None
    for slot,image in eye.reader:
        if slot not in expected:
            continue
        if len(samples)%10==0:
            stop()
        scale=magnification(slot)
        if scale!=1.:
            image=cv2.warpPerspective(image,warp(eye.lens.center,scale),(eye.lens.w,eye.lens.h),
                                      flags=cv2.INTER_LINEAR)
        start=perf_counter()
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        if solver is None:
            if slot!=0:
                raise ValueError('missing calibration')
            solver=CenterScale(gray,eye.lens.center)
        fit=solver.measure(gray)
        if fit.scale is not None:
            eye.nominal=matrix(eye.lens.center,fit.scale)@nominal
        registered=perf_counter()
        right,available,prep,infer=(eye.detect(slot,image) if fit.scale is not None
                                    else ([],False,0.,0.))
        total=perf_counter()-start
        samples.append(dict(slot=slot,zoom=scale,available=available,
            views=[expected[slot]['views'][0],right],fit=asdict(fit),
            registration_s=registered-start,seconds_b=[registered-start+prep,infer,total]))
    if [r['slot'] for r in samples]!=list(expected):
        raise ValueError('unmatched slots')
    summary=dict(control['summary'],mode='center',group=False,
                 epochs=[control['summary']['epochs'][0],eye.tracker.epochs])
    return dict(summary=summary,cameras=control['cameras'],samples=samples)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('parent','fixed','original','new','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.until.tzinfo is None:
        p.error('deadline requires UTC offset')
    def stopped():
        return (datetime.now(timezone.utc)>=a.until or
                any((d/'STOP').exists() for d in (a.output,a.output.parent,*a.stop_dir)) or
                shutil.disk_usage(a.output.parent).free<17*1024**3)
    def stop():
        if stopped():
            raise InterruptedError('stop, deadline or disk reserve')
        wait_for_memory(448,stopped)
    stop()
    wait_for_memory(1024,stopped)
    import cv2
    from .paired_models import fingerprint,image_signature
    from .reserve_protocol import digest,identifier,write_once
    cv2.setNumThreads(1)
    settings,plan=inputs(a.parent)
    if fingerprint()!=settings:
        raise ValueError('different detector or environment')
    code={k:digest(Path(__file__).with_name(k+'.py'))
          for k in ('digital_zoom','scale_replay','center_scale')}
    manifest=dict(study='centered_scale_v1',parent=digest(a.parent),settings=settings,plan=plan,code=code)
    tag=identifier(manifest)
    a.output.mkdir(exist_ok=True)
    config=a.output/'manifest.json'
    if config.exists():
        if identifier(json.loads(config.read_bytes()))!=tag:
            raise ValueError('different plan')
    else:
        write_once(config,manifest)
    for j,cell in enumerate(plan,1):
        stop()
        dst=a.output/f'job{j:03}'
        if dst.exists():
            info=json.loads((dst/'complete.json').read_bytes())
            if (info['job']!=j or info['plan']!=tag or info['trace']!=digest(dst/'motion.json')):
                raise ValueError('different existing run')
            continue
        wait_for_memory(640,stopped)
        if datetime.now(timezone.utc)+timedelta(seconds=90)>=a.until:
            break
        base=getattr(a,cell['cohort'])/('{config}_{sky}_1'.format(**cell))
        ref=a.fixed/('job%03d'%cell['job'])/'motion.json'
        def verify():
            stop()
            if image_signature(base)!=cell['sha'] or digest(ref)!=cell['trace']:
                raise ValueError('source drift')
        verify()
        started=datetime.now(timezone.utc).isoformat()
        result=evaluate(base,json.loads(ref.read_bytes()),stop)
        verify()
        with TemporaryDirectory(dir=a.output) as tmp:
            stage=Path(tmp)/'stage'
            stage.mkdir()
            with (stage/'motion.json').open('x') as f:
                json.dump(result,f,separators=(',',':'),allow_nan=False)
            write_once(stage/'complete.json',dict(plan=tag,job=j,start_utc=started,
                       trace=digest(stage/'motion.json')))
            stop()
            stage.rename(dst)
        print('Finished',j,'of',len(plan),cell['config'],cell['sky'],flush=True)


if __name__=='__main__':
    main()
