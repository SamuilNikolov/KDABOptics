"""Compare full and cropped fixed views to the archived moving camera on identical inputs."""
import argparse
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import time

import psutil


def order(keys):
    """Run the backlit twin pair first, then use a deterministic order independent of labels."""
    def rank(cell):
        shot,sky=cell
        pilot=sky=='backlight' and shot in ('twin42','twin62')
        return (not pilot,sha256((shot+'|'+sky).encode()).hexdigest())
    return sorted(keys,key=rank)


def jobs(keys):
    for i,(shot,sky) in enumerate(order(keys)):
        for mode in (('fixed','trim') if i%2==0 else ('trim','fixed')):
            yield shot,sky,mode


def verify(before,after,mode):
    for key in ('shot','sky','profile','edge'):
        if before['summary'][key]!=after['summary'][key]:
            raise ValueError('condition changed')
    if (before['summary']['mode']!='registered' or after['summary']['mode']!=mode
            or mode not in ('fixed','trim') or before['cameras']!=after['cameras']
            or before['summary']['profile']!='Guarded 811'):
        raise ValueError('camera or profile mismatch')
    changes=0
    for a,b in zip(before['samples'],after['samples'],strict=True):
        if a['slot']!=b['slot'] or not b['available']:
            raise ValueError('exposure mismatch or failed fixed crop')
        changes+=int(a['views'][0]!=b['views'][0])
    return changes


def sufficient(min_mb):
    return psutil.virtual_memory().available>=min_mb*1024**2


def wait_for_memory(min_mb,stop):
    reported=False
    while not sufficient(min_mb):
        if stop():
            raise InterruptedError('stop requested')
        if not reported:
            print('Waiting for memory headroom',min_mb,'MiB',flush=True)
            reported=True
        time.sleep(10.)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('grid','original','original_replay','new','new_replay','destination'):
        p.add_argument(field,type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--limit',type=int,default=110)
    a=p.parse_args()
    if a.until.tzinfo is None or not 1<=a.limit<=110:
        p.error('need an offset on the deadline and a limit of 1 to 110 controls')
    def stopped():
        return (any((d/'STOP').exists() for d in [*a.stop_dir,a.destination,a.destination.parent])
                or datetime.now(timezone.utc)>=a.until)
    if stopped():
        raise SystemExit('stopped')
    wait_for_memory(1024,stopped)
    import cv2
    from .paired_models import fingerprint,image_signature
    from .moving_replay import simulate
    from .reserve_protocol import digest,identifier,write_once
    cv2.setNumThreads(1)
    settings=fingerprint()
    db=sqlite3.connect(a.grid.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        info={k:json.loads(v) for k,v in db.execute('SELECT * FROM metadata')}
        cells={(config,sky):(cohort,key) for config,sky,cohort,key in db.execute(
             "SELECT config,sky,cohort,source_sha256 FROM cells WHERE profile='guarded'")}
    finally:
        db.close()
    if info['protocol']!='weather_crossover_v1' or len(cells)!=55:
        raise ValueError('incomplete weather design')
    source={}
    for cohort in ('original','new'):
        root=getattr(a,cohort+'_replay')
        manifest=json.loads((root/'manifest.json').read_text())
        if manifest!=info['sources'][cohort]['replay']:
            raise ValueError('different registered campaign')
        if {k:v for k,v in manifest.items() if k!='order_sha256'}!=settings:
            raise ValueError('engine, code or detector changed')
        for file in root.glob('*/pair.json'):
            record=json.loads(file.read_text())
            base=getattr(a,cohort)/file.parent.name
            path=file.parent/'guarded'/'motion.json'
            ref=(cohort,record['input_sha256'])
            if ref in source:
                raise ValueError('ambiguous input')
            source[ref]=base,path,record['outputs']['guarded']
    if set(source)!=set(cells.values()):
        raise ValueError('unmatched images')
    protocol=dict(study='fixed_controls_v1',grid=digest(a.grid),config=settings,
                  archived=[(key,rec[2]) for key,rec in sorted(source.items())],
                  plan=list(jobs(cells)),controller=digest(Path(__file__)))
    fingerprint_id=identifier(protocol)
    a.destination.mkdir(parents=True,exist_ok=True)
    plan=a.destination/'manifest.json'
    if not plan.exists():
        write_once(plan,protocol)
    elif identifier(json.loads(plan.read_text()))!=fingerprint_id:
        raise ValueError('different control plan')
    count=0
    for number,(shot,sky,mode) in enumerate(jobs(cells),1):
        if stopped():
            raise SystemExit('stopped')
        ref=cells[shot,sky]
        base,before,expected=source[ref]
        folder=a.destination/f'job{number:03}'
        if folder.exists():
            header=json.loads((folder/'complete.json').read_text())
            if (header['job']!=number or header['plan']!=fingerprint_id
                    or header['trace']!=digest(folder/'motion.json')):
                raise ValueError('changed output')
            continue
        if count==a.limit:
            break
        wait_for_memory(640,stopped)
        if datetime.now(timezone.utc)+timedelta(minutes=2)>=a.until:
            break
        if shutil.disk_usage(a.destination).free<17*1024**3:
            raise OSError('low disk headroom')
        if image_signature(base)!=ref[1] or digest(before)!=expected:
            raise ValueError('input files changed')
        start=datetime.now(timezone.utc).isoformat()
        result=simulate(base,mode,'guarded',lambda:stopped() or not sufficient(384))
        if stopped() or image_signature(base)!=ref[1] or digest(before)!=expected:
            raise InterruptedError('stopped or sources changed')
        changed=verify(json.loads(before.read_bytes()),result,mode)
        with TemporaryDirectory(dir=a.destination) as tmp:
            stage=Path(tmp)/'stage'
            stage.mkdir()
            with (stage/'motion.json').open('x') as f:
                json.dump(result,f,separators=(',',':'),allow_nan=False)
            write_once(stage/'complete.json',dict(plan=fingerprint_id,job=number,cohort=ref[0],
                       source=ref[1],archived=expected,start_utc=start,first_eye_differences=changed,
                       trace=digest(stage/'motion.json')))
            stage.rename(folder)
        count+=1
        print('Control',number,'of 110',shot,sky,mode,'first eye changes',changed,flush=True)


if __name__=='__main__':
    main()
