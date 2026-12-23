"""Bounded continuous experiments with paired 1 Hz metadata and camera controls."""
import argparse
import csv
from datetime import datetime
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import clips
from .latency_study import summarize
from .latency_run import exclusive,save,now
from .latency_witness import replay,METHODS,CONDITIONS,SIZES,OFFSETS

RULES = ('bias','joint','guard_image','contrast')
COUNTS = ('false','raw','identity_failed','signed','within5')
BLOCK = len(CONDITIONS)*len(SIZES)*len(OFFSETS)


def specification(index):
    # Each timing quality in the group of eight gets the same histories.
    group,k = divmod(index,len(CONDITIONS))
    return 500000+group,CONDITIONS[k],SIZES[group%len(SIZES)],OFFSETS[group%len(OFFSETS)]


def case(rec,sizes):
    result = np.zeros((4,len(RULES)),np.uint8)
    shifts = [s for a in sizes for s in (a,-a)]
    for r in summarize([rec],{}):
        if r['method'] in RULES:
            result[shifts.index(r['shift']),RULES.index(r['method'])] = sum(
                r[c]<<i for i,c in enumerate(COUNTS))
    return result


def batch(folder,source,index,fleet,deadline):
    seed,quality,sizes,offset = specification(index)
    records = []
    for name in sorted(clips()):
        if time.time()>=deadline or (folder/'STOP').exists():
            return None
        records.append([case(r,sizes) for r in replay(name,seed,source,fleet,quality,sizes,offset)])
    a = np.asarray(records,np.uint8)
    raw = a.tobytes()
    blob = gzip.compress(raw,mtime=0)
    return dict(index=index,seed=seed,quality=quality,sizes=sizes,offset=offset,
                shape=list(a.shape),sha256=sha256(raw).hexdigest(),outcomes=blob.hex())


def decode(row):
    seed,quality,sizes,offset = specification(row['index'])
    if (seed,quality,sizes,offset)!=(row['seed'],row['quality'],tuple(row['sizes']),row['offset']):
        raise ValueError('wrong study schedule')
    raw = gzip.decompress(bytes.fromhex(row['outcomes']))
    shape = (len(clips()),len(METHODS),4,len(RULES))
    if tuple(row['shape'])!=shape or sha256(raw).hexdigest()!=row['sha256']:
        raise ValueError('corrupted case')
    a = np.frombuffer(raw,np.uint8).reshape(shape)
    if not np.all((a&1)==(a[:,:,:1,:]&1)):
        raise ValueError('inconsistent control')
    return (a[...,None]>>np.arange(len(COUNTS)))&1


def manifest(deadline):
    modules = ('latency_bank','latency_study','latency_witness','epoch_shift','epoch_bias',
               'freshness','freshness_trials','witness_run','latency_run')
    return dict(clips=clips(),modes=METHODS,rules=RULES,counts=COUNTS,deadline=deadline,
                source={m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
                    b'\r\n',b'\n')).hexdigest() for m in modules})


def read(folder,limit=None):
    data = json.loads((folder/'design.json').read_text())
    if data!=json.loads(json.dumps(manifest(data['deadline']))):
        raise ValueError('experiment definition differs')
    index = 0
    while limit is None or index<limit:
        file = folder/f'{index:06d}.json'
        if not file.exists():
            if limit is None:
                break
            raise ValueError('incomplete experiment')
        row = json.loads(file.read_text())
        if row['index']!=index:
            raise ValueError('out of sequence')
        yield row,decode(row)
        index += 1


def run(folder,source,deadline,limit=None):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        if not 0<deadline-time.time()<=43200.:
            raise ValueError('choose a future UTC deadline within 12 hours')
        design = folder/'design.json'
        if not design.exists():
            save(design,manifest(deadline))
        index = sum(1 for _ in read(folder))
        start = index
        begin = time.time()
        fleet = Fleet()
        def status(state):
            save(folder/'progress.json',dict(state=state,pid=os.getpid(),started=begin,
                 updated=now(),elapsed_s=round(time.time()-begin,3),deadline=deadline,
                 first=start,batches=index,scenarios=index*len(clips())*len(METHODS)*5))
        status('active')
        final = 'deadline'
        try:
            while time.time()<deadline:
                if (folder/'STOP').exists():
                    final = 'requested_stop'
                    break
                if limit is not None and index-start>=limit:
                    final = 'limit'
                    break
                if index>=40000 or shutil.disk_usage(folder).free<3*1024**3:
                    final = 'disk_limit'
                    break
                t = time.time()
                row = batch(folder,source,index,fleet,deadline)
                if row is None:
                    final = 'requested_stop' if (folder/'STOP').exists() else 'deadline'
                    break
                row.update(finished=now(),elapsed_s=round(time.time()-t,3))
                decode(row)
                save(folder/f'{index:06d}.json',row)
                index += 1
                status('active')
        except BaseException:
            status('failed')
            raise
        status(final)


def report(folder,dest,limit):
    if limit<=0 or limit%len(CONDITIONS):
        raise ValueError('use complete paired sets')
    totals = {}
    for row,data in read(folder,limit):
        key = row['quality']
        values = data.sum(axis=(0,2))
        values[:,:,0] //= 4
        if key not in totals:
            totals[key] = np.zeros_like(values)
        totals[key] += values
    controls = limit//len(CONDITIONS)*len(clips())
    with dest.open('x',newline='',encoding='utf8') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['condition','clock','rule','controls','shifted',*COUNTS])
        for k,v in totals.items():
            for i,m in enumerate(METHODS):
                for j,r in enumerate(RULES):
                    writer.writerow([k,m,r,controls,4*controls,*v[i,j]])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--limit',type=int)
    p.add_argument('--report',type=Path)
    args = p.parse_args()
    if args.report:
        if not args.limit:
            p.error('set --limit to the number of completed batches to include')
        report(args.folder,args.report,args.limit)
    else:
        if not args.until or args.until.tzinfo is None:
            p.error('give a timezone-aware deadline')
        run(args.folder,args.source,args.until.timestamp(),args.limit)
