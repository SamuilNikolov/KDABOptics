"""Bounded and paced offscreen stereo processing on the KDAB rotation clips."""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack,closing
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter,sleep

from .fixed_controls import sufficient,wait_for_memory


def order(cells):
    for i,cell in enumerate(cells):
        for capacity in ((1,2) if i%2==0 else (2,1)):
            yield cell,capacity


def run_stream(images,eyes,group,capacity,stop):
    """One ordered executor per camera plus one for fusion. No frame can enter early."""
    if capacity not in (1,2):
        raise ValueError('invalid capacity')
    pending=deque()
    rows=[]
    epoch=None
    last=-1
    def complete(s,ready,admit,a,b):
        left,la,lb,_,_=a.result()
        right,ra,rb,available,fit=b.result()
        start=perf_counter()-epoch
        targets=group.step(s,left,right)
        for r in targets:
            if r['prediction'] is not None:
                r['prediction']=r['prediction'].tolist()
        finish=perf_counter()-epoch
        return dict(slot=s,views=[left,right],available=available,fit_s=fit,group=targets,
                    clock=[ready,admit,la,lb,ra,rb,start,finish])
    def eye(which,slot,img):
        begin=perf_counter()-epoch
        hits,ok,registration=eyes[which](slot,img)
        return hits,begin,perf_counter()-epoch,ok,registration
    with ExitStack() as stack:
        p,q,f=[stack.enter_context(ThreadPoolExecutor(max_workers=1)) for _ in range(3)]
        for slot,x,y in images:
            if not last<slot<480 or last<0 and slot!=0:
                raise ValueError('unordered or missing opening image')
            if slot//15!=last//15:
                stop()
            last=slot
            if epoch is None:
                epoch=perf_counter()
            ready=perf_counter()-epoch
            if len(pending)==capacity:
                rows.append(pending.popleft().result())
            remaining=slot/30.-(perf_counter()-epoch)
            if remaining>0.:
                sleep(remaining)
            admit=perf_counter()-epoch
            a=p.submit(eye,0,slot,x)
            b=q.submit(eye,1,slot,y)
            pending.append(f.submit(complete,slot,ready,admit,a,b))
        rows.extend(job.result() for job in pending)
    if not rows:
        raise ValueError('empty replay')
    return rows


def run(base,capacity,reference,stop):
    import cv2
    from .moving_replay import Eye,common,GroupTracker
    from .projective_replay import projection_change
    from .scale_similarity import Similarity
    a,b=Eye(base/'0','guarded','fixed'),Eye(base/'1','guarded','trim')
    cameras=dict(cam0=a.meta['cameras']['cam0'],cam1=b.meta['cameras']['cam0'])
    if (cameras!=reference['cameras'] or reference['summary']['mode']!='similarity'
            or reference['summary']['profile']!=a.tracker.name):
        raise ValueError('different cameras or detector')
    nominal=b.nominal.copy()
    solver=None
    def images():
        for s,x,y in common(a.reader,b.reader):
            if s:
                h=projection_change(b.lens,s)
                y=cv2.warpPerspective(y,h,(b.lens.w,b.lens.h),flags=cv2.INTER_LINEAR)
            yield s,x,y
    def left(s,x):
        if s==0:
            cv2.setRNGSeed(449)
        hits,ok,_,_=a.detect(s,x)
        return hits,ok,0.
    def right(s,y):
        nonlocal solver
        start=perf_counter()
        gray=cv2.cvtColor(y,cv2.COLOR_BGR2GRAY)
        if s==0:
            cv2.setRNGSeed(442)
            solver=Similarity(gray,b.lens.center)
        result=solver.estimate(gray)
        if result.transform is None:
            return [],False,perf_counter()-start
        b.nominal=result.transform@nominal
        fit=perf_counter()-start
        hits,ok,_,_=b.detect(s,y)
        return hits,ok,fit
    group=GroupTracker(a.lens,b.lens)
    samples=run_stream(images(),(left,right),group,capacity,stop)
    changes=[0,0]
    for old,row in zip(reference['samples'],samples,strict=True):
        if old['slot']!=row['slot']:
            raise ValueError('different camera epochs')
        for i in (0,1):
            changes[i]+=int(old['views'][i]!=row['views'][i])
    stats=dict(reference['summary'],epochs=[a.tracker.epochs,b.tracker.epochs],
               group=True,capacity=capacity,changed_views=changes)
    return dict(summary=stats,cameras=cameras,samples=samples)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent','traces','original','new','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--limit',type=int,default=30)
    a=p.parse_args()
    if a.until.tzinfo is None or not 1<=a.limit<=30:
        p.error('UTC deadline and limit between 1 and 30 required')
    def halted():
        return (datetime.now(timezone.utc)>=a.until or
                any((d/'STOP').exists() for d in (a.output,a.output.parent,*a.stop_dir)) or
                shutil.disk_usage(a.output.parent).free<17*1024**3)
    def stop():
        if halted():
            raise InterruptedError('stop, deadline or disk reserve')
        if not sufficient(320):
            raise MemoryError('low memory during timed sample')
    if halted():
        raise SystemExit('stopped')
    wait_for_memory(1024,halted)
    import cv2
    from .paired_models import fingerprint,image_signature
    from .reserve_protocol import digest,identifier,write_once
    cv2.setNumThreads(1)
    with closing(sqlite3.connect(a.parent.resolve().as_uri()+'?mode=ro',uri=True)) as parent:
        meta={k:json.loads(v) for k,v in parent.execute('SELECT * FROM meta')}
        parent.row_factory=sqlite3.Row
        cells=[dict(r) for r in parent.execute("""SELECT * FROM sources JOIN runs USING(sha)
              WHERE mode='similarity' ORDER BY config,sky""")]
    settings=fingerprint()
    code={k:digest(Path(__file__).with_name(k+'.py')) for k in ('paced_stereo','projective_replay',
           'scale_similarity','center_scale','digital_zoom','moving_replay','live_pair','live_group')}
    if (len(cells)!=15 or meta['study']!='projective_audit_v1' or meta['plan']['settings']!=settings
            or any(v!=meta['plan']['code'][k] for k,v in code.items() if k in meta['plan']['code'])):
        raise ValueError('campaign or implementation mismatch')
    plan=list(order(cells))
    manifest=dict(study='paced_stereo_v1',parent=digest(a.parent),settings=settings,plan=plan,
                  code=code,cv_seeds=[449,442],clock='seconds since first input ready')
    tag=identifier(manifest)
    a.output.mkdir(exist_ok=True)
    cfg=a.output/'manifest.json'
    if cfg.exists():
        if identifier(json.loads(cfg.read_bytes()))!=tag:
            raise ValueError('incompatible replay')
    else:
        write_once(cfg,manifest)
    made=0
    for i,(cell,capacity) in enumerate(plan,1):
        if halted() or made>=a.limit:
            break
        target=a.output/f'job{i:03}'
        if target.exists():
            old=json.loads((target/'complete.json').read_bytes())
            if old['job']!=i or old['plan']!=tag or old['trace']!=digest(target/'motion.json'):
                raise ValueError('changed output')
            continue
        base=getattr(a,cell['cohort'])/'{config}_{sky}_1'.format(**cell)
        baseline=a.traces/('job%03d'%cell['job'])/'motion.json'
        def verify():
            if image_signature(base)!=cell['sha'] or digest(baseline)!=cell['trace']:
                raise ValueError('different inputs')
        verify()
        reference=json.loads(baseline.read_bytes())
        failures=[]
        while True:
            wait_for_memory(768,halted)
            if datetime.now(timezone.utc)+timedelta(seconds=90)>=a.until:
                return
            start=datetime.now(timezone.utc).isoformat()
            try:
                result=run(base,capacity,reference,stop)
                break
            except MemoryError:
                failures.append(start)
                print('Discarded incomplete run for memory at job',i,flush=True)
                if len(failures)>=3:
                    raise
        verify()
        if halted():
            return
        with TemporaryDirectory(dir=a.output) as tmp:
            stage=Path(tmp)/'stage'
            stage.mkdir()
            with (stage/'motion.json').open('x') as f:
                json.dump(result,f,separators=(',',':'),allow_nan=False)
            write_once(stage/'complete.json',dict(job=i,plan=tag,start_utc=start,
                   trace=digest(stage/'motion.json'),incomplete_for_memory=failures))
            stage.rename(target)
        made+=1
        print('Finished',i,'of',len(plan),'capacity',capacity,
              'changed frames',result['summary']['changed_views'],flush=True)


if __name__=='__main__':
    main()
