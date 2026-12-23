"""Resumable wall-clock-limited study with atomic checkpoints and a single writer."""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import time

from flight import Fleet
from .freshness_trials import draw,clips
from .latency_bank import histories,simulate,PROFILES,FEATURES,RULES,SHIFTS


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path,record):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(record,sort_keys=True,allow_nan=False)+'\n',encoding='utf8')
    # A concurrent Windows reader can briefly deny rename/delete sharing.
    for attempt in range(9):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt==8:
                raise
            time.sleep(min(.02*2**attempt,.4))


@contextmanager
def exclusive(folder):
    with (folder/'writer.lock').open('a+b') as f:
        if os.name=='nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def batch(folder,source,seed,fleet,deadline):
    rows = []
    for name in sorted(clips()):
        if time.time()>=deadline or (folder/'STOP').exists():
            return None
        scene = draw(name,seed,source,fleet)
        for p,start,extra,packets,repeats in histories(scene,seed,name):
            rec = simulate(scene,start,packets,repeats)
            rows.append(dict(clip=name,seed=seed,profile=p,change=extra,rows=rec))
    raw = b''.join((json.dumps(r,allow_nan=False,separators=(',',':'))+'\n').encode() for r in rows)
    tmp = folder/f'{seed:07d}.part'
    tmp.write_bytes(gzip.compress(raw,compresslevel=3,mtime=0))
    out = tmp.with_suffix('.gz')
    tmp.replace(out)
    return dict(seed=seed,bytes=out.stat().st_size,scenarios=len(rows)*len(SHIFTS),
                sha256=sha256(raw).hexdigest())


def run(folder,source,deadline,limit=None):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        if deadline<=time.time() or deadline-time.time()>43200.:
            raise ValueError('use a future UTC deadline within 12 hours')
        schema = dict(study='latency936',features=FEATURES,rules=RULES,profiles=PROFILES,
                      shifts=SHIFTS,clips=clips(),deadline=deadline,
                      source={n:sha256(Path(__file__).with_name(n+'.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest()
                              for n in ('latency_bank','epoch_shift','epoch_bias','freshness','freshness_trials')})
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=json.loads(json.dumps(schema)):
            raise ValueError('study definition changed, use a separate directory')
        save(manifest,schema)
        begin = time.time()
        fleet = Fleet()
        seed = 10000
        total = 0
        while (p:=folder/f'{seed:07d}.gz').exists():
            total += p.stat().st_size
            seed += 1
        first = seed
        def status(state):
            save(folder/'progress.json',dict(state=state,pid=os.getpid(),started=begin,updated=now(),
                                        first=first,next_seed=seed,batches=seed-10000,bytes=total,
                                        deadline=deadline,elapsed_s=round(time.time()-begin,2)))
        status('active')
        final = 'deadline'
        try:
            while time.time()<deadline:
                if (folder/'STOP').exists():
                    final = 'requested_stop'
                    break
                if limit is not None and seed-first>=limit:
                    final = 'limit'
                    break
                if total>1500*1024**2 or shutil.disk_usage(folder).free<3*1024**3:
                    final = 'disk_limit'
                    break
                start = time.time()
                rec = batch(folder,source,seed,fleet,deadline)
                if rec is None:
                    final = 'requested_stop' if (folder/'STOP').exists() else 'deadline'
                    break
                rec.update(finished=now(),elapsed_s=round(time.time()-start,3))
                with (folder/'batches.jsonl').open('a',encoding='utf8') as out:
                    out.write(json.dumps(rec)+'\n')
                seed += 1
                total += rec['bytes']
                status('active')
        except BaseException:
            status('failed')
            raise
        status(final)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--limit',type=int)
    args = p.parse_args()
    if args.until.tzinfo is None:
        p.error('give a timezone-aware deadline')
    run(args.out,args.source,args.until.timestamp(),args.limit)
