"""Replay recorded stereo inputs with fixed pre-detection admission schedules."""
import argparse
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

from .fixed_controls import sufficient,wait_for_memory
from .paced_stereo import run_stream
from .repeat_midday import manifest as midday

RATES=(30,25,20)


def admit(slot,rate):
    """Preserve the full 10 Hz query grid, without consulting image contents."""
    if not 0<=slot<480 or rate not in RATES:
        raise ValueError('invalid exposure or rate')
    return rate==30 or slot%(6 if rate==25 else 3)!=2


def order(cells):
    if len(cells)!=5 or len({r['sha'] for r in cells})!=5:
        raise ValueError('expected five different inputs')
    for block in range(2):
        for j in range(5):
            i=(j+2*block)%5
            k=i%3
            rates=RATES[k:]+RATES[:k]
            for hz in (reversed(rates) if block else rates):
                yield block,cells[i],hz


def weather_order(cells):
    by_sky={sky:list(order([r for r in cells if r['sky']==sky]))
            for sky in ('cold-front','sunset')}
    configs=sorted({c['config'] for c in cells if c['sky'] in by_sky})
    if len(configs)!=5:
        raise ValueError('five paired passages required')
    for front,sun in zip(*by_sky.values(),strict=True):
        if front[1]['config']!=sun[1]['config'] or front[2]!=sun[2]:
            raise ValueError('weather pairing changed')
        # Alternate skies at the same rate. Reverse their order on the repeat.
        reverse=(configs.index(front[1]['config'])+front[0])%2
        yield from ((sun,front) if reverse else (front,sun))


def manifest(parent,weather=False):
    from .reserve_protocol import digest
    original=midday(parent)['original']
    cells=[cell for cell,cap in original['plan'] if cap==1 and (weather or cell['sky']=='high-noon')]
    return dict(study='weather_admission_v1' if weather else 'admit_stereo_v1',
               parent=digest(parent),original=original,
               code={k:digest(Path(__file__).with_name(k+'.py')) for k in
                     ('admit_stereo','repeat_midday','pixel_tracks','stereo_stream','fixed_controls')},
               capacity=1,plan=list(weather_order(cells) if weather else order(cells)))


def replay(base,hz,ref,stop):
    import cv2
    from .moving_replay import Eye,common,GroupTracker
    from .projective_replay import projection_change
    from .scale_similarity import Similarity
    a,b=Eye(base/'0','guarded','fixed'),Eye(base/'1','guarded','trim')
    cameras=dict(cam0=a.meta['cameras']['cam0'],cam1=b.meta['cameras']['cam0'])
    if (cameras!=ref['cameras'] or ref['summary']['mode']!='similarity'
            or ref['summary']['profile']!=a.tracker.name):
        raise ValueError('different input or detector')
    nominal=b.nominal.copy()
    solver=None
    dropped=[]
    def images():
        for s,x,y in common(a.reader,b.reader):
            if s:
                h=projection_change(b.lens,s)
                y=cv2.warpPerspective(y,h,(b.lens.w,b.lens.h),flags=cv2.INTER_LINEAR)
            # Decode and apply the input camera motion in every arm. Neither detector
            # nor the registration estimator may see a rejected exposure.
            if admit(s,hz):
                yield s,x,y
            else:
                dropped.append(s)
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
    rows=run_stream(images(),(left,right),group,1,stop)
    expected=[r for r in ref['samples'] if admit(r['slot'],hz)]
    if (sorted(dropped+[r['slot'] for r in rows])!=[r['slot'] for r in ref['samples']] or
            [r['slot'] for r in rows]!=[r['slot'] for r in expected]):
        raise ValueError('different recording grid')
    changes=[sum(x['views'][j]!=y['views'][j] for x,y in zip(rows,expected,strict=True))
             for j in range(2)]
    summary=dict(ref['summary'],epochs=[a.tracker.epochs,b.tracker.epochs],
                 group=True,capacity=1,rate=hz,changed_views=changes)
    return dict(summary=summary,cameras=cameras,samples=rows,dropped=dropped)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('parent','traces','original','new','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--weather',action='store_true',help='alternate cold-front and sunset traces')
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.until.tzinfo is None:
        p.error('deadline with UTC offset required')
    def halted():
        return (datetime.now(timezone.utc)>=a.until or
            any((d/'STOP').exists() for d in (a.output,a.output.parent,*a.stop_dir)) or
            shutil.disk_usage(a.output.parent).free<17*1024**3)
    def stop():
        if halted():
            raise InterruptedError('stop, disk or deadline')
        if not sufficient(320):
            raise MemoryError('low memory')
    if halted():
        raise SystemExit('stopped')
    wait_for_memory(1024,halted)
    import cv2
    from .paired_models import fingerprint,image_signature
    from .reserve_protocol import digest,identifier,write_once
    cv2.setNumThreads(1)
    spec=manifest(a.parent,a.weather)
    if spec['original']['settings']!=fingerprint():
        raise ValueError('detector or runtime changed')
    tag=identifier(spec)
    a.output.mkdir(exist_ok=True)
    plan=a.output/'manifest.json'
    if not plan.exists():
        write_once(plan,spec)
    elif identifier(json.loads(plan.read_bytes()))!=tag:
        raise ValueError('different study')
    for j,(block,cell,hz) in enumerate(spec['plan'],1):
        if halted():
            return
        dest=a.output/f'job{j:03}'
        if dest.exists():
            stamp=json.loads((dest/'complete.json').read_bytes())
            if stamp['job']!=j or stamp['plan']!=tag or digest(dest/'motion.json')!=stamp['trace']:
                raise ValueError('changed run')
            continue
        raw=getattr(a,cell['cohort'])/'{config}_{sky}_1'.format(**cell)
        trace=a.traces/('job%03d'%cell['job'])/'motion.json'
        def verify():
            if image_signature(raw)!=cell['sha'] or digest(trace)!=cell['trace']:
                raise ValueError('source changed')
        verify()
        ref=json.loads(trace.read_bytes())
        slots=[row['slot'] for row in ref['samples']]
        if (slots!=sorted(set(slots)) or not slots or slots[0]!=0 or slots[-1]>=480 or
                (not a.weather and len(slots)!=480)):
            raise ValueError('invalid recording grid')
        retry=[]
        while True:
            wait_for_memory(768,halted)
            if datetime.now(timezone.utc)+timedelta(seconds=90)>=a.until:
                return
            start=datetime.now(timezone.utc).isoformat()
            try:
                data=replay(raw,hz,ref,stop)
                break
            except MemoryError:
                retry.append(start)
                print('Incomplete due to memory',j,flush=True)
                if len(retry)>=3:
                    raise
        verify()
        if halted():
            return
        with TemporaryDirectory(dir=a.output) as tmp:
            stage=Path(tmp)/'stage'
            stage.mkdir()
            with (stage/'motion.json').open('x') as f:
                json.dump(data,f,allow_nan=False,separators=(',',':'))
            write_once(stage/'complete.json',dict(job=j,plan=tag,start_utc=start,
                       trace=digest(stage/'motion.json'),incomplete_for_memory=retry))
            stage.rename(dest)
        print('Finished',j,'of',len(spec['plan']),'rate',hz,'changed',data['summary']['changed_views'],flush=True)


if __name__=='__main__':
    main()
