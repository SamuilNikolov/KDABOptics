"""Repeat the measured stereo protocol in opposite orders on all midday passages."""
import argparse
from contextlib import closing
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from .fixed_controls import sufficient,wait_for_memory
from .paced_stereo import run


def order(cells):
    if len(cells)!=5 or len({r['sha'] for r in cells})!=5:
        raise ValueError('five distinct source recordings required')
    for block in (0,1):
        for j in range(5):
            i=(j+2*block)%5
            for cap in ((1,2) if (i+block)%2==0 else (2,1)):
                yield block,cells[i],cap


def manifest(parent):
    from .reserve_protocol import digest
    with closing(sqlite3.connect(parent.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if meta['study']!='paced_stereo_audit_v1':
        raise ValueError('different study')
    prior=meta['plan']
    if any(digest(Path(__file__).with_name(k+'.py'))!=v for k,v in prior['code'].items()):
        raise ValueError('replay implementation changed')
    cells=[cell for cell,cap in prior['plan'] if cap==1 and cell['sky']=='high-noon']
    return dict(study='repeat_midday_v1',parent=digest(parent),original=prior,
                controller=digest(Path(__file__)),plan=list(order(cells)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('parent','traces','original','new','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.until.tzinfo is None:
        p.error('UTC offset required')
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
    spec=manifest(a.parent)
    if spec['original']['settings']!=fingerprint():
        raise ValueError('detector or runtime changed')
    tag=identifier(spec)
    a.output.mkdir(exist_ok=True)
    plan=a.output/'manifest.json'
    if not plan.exists():
        write_once(plan,spec)
    elif identifier(json.loads(plan.read_bytes()))!=tag:
        raise ValueError('different study')
    for j,(block,cell,cap) in enumerate(spec['plan'],1):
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
        retry=[]
        while True:
            wait_for_memory(768,halted)
            if datetime.now(timezone.utc)+timedelta(seconds=90)>=a.until:
                return
            start=datetime.now(timezone.utc).isoformat()
            try:
                data=run(raw,cap,ref,stop)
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
        print('Finished',j,'of 20, capacity',cap,'changed',data['summary']['changed_views'],flush=True)


if __name__=='__main__':
    main()
