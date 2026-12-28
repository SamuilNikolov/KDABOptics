"""Re-run the detector and tracker on a frozen keep mask from measured service costs."""
import argparse
from datetime import datetime,timezone
import json
from math import isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import cv2

from .moving_replay import simulate
from .paired_models import fingerprint,image_signature
from .reserve_protocol import digest,identifier,write_once


def schedule(rows,latest):
    """Single worker at 30 Hz. Replace a waiting job if a newer pair has arrived."""
    if not rows or rows[0][0]!=0:
        raise ValueError('missing initial exposure')
    end=0.
    last=-1
    completions={}
    for i,(s,cost) in enumerate(rows):
        if type(s)!=int or not last<s<480 or not isfinite(cost) or cost<=0.:
            raise ValueError('invalid service trace')
        last=s
        # At dispatch, all arrivals through the previous completion are already
        # known. Never inspect the service cost of an unstarted job to decide.
        if latest and i+1<len(rows) and rows[i+1][0]/30.<=end:
            continue
        end=max(end,s/30.)+cost
        completions[s]=end
    return completions


def subset(source,target,slots):
    """Copy whole encoded frames without recompression. Keep original time indices."""
    data=json.loads((source/'capture.json').read_text())
    target.mkdir()
    frames=[]
    with (source/'frames.mjpg').open('rb') as inp,(target/'frames.mjpg').open('xb') as out:
        for s,offset,n,k in data['frames']:
            if s in slots:
                inp.seek(offset)
                blob=inp.read(n)
                if n<=0 or len(blob)!=n or not blob.endswith(b'\xff\xd9'):
                    raise ValueError('truncated image')
                frames.append([s,out.tell(),n,k])
                out.write(blob)
    if [r[0] for r in frames]!=sorted(slots):
        raise ValueError('missing or duplicate exposure')
    data['frames']=frames
    write_once(target/'capture.json',data)


def replay(base,out,arm,slots,source_hash,stop):
    if image_signature(base)!=source_hash:
        raise ValueError('input differs from measured run')
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder=Path(tmp)/base.name
        folder.mkdir()
        for eye in ('0','1'):
            subset(base/eye,folder/eye,slots)
        (folder/'complete').touch()
        result=simulate(folder,'registered',arm,stop)
    if ([r['slot'] for r in result['samples']]!=sorted(slots)
            or image_signature(base)!=source_hash):
        raise ValueError('changed input during replay')
    if stop():
        raise InterruptedError('stopped')
    out.mkdir()
    with (out/'motion.json').open('x') as file:
        json.dump(result,file,separators=(',',':'),allow_nan=False)
    (out/'complete').write_text('registered/'+arm)
    return digest(out/'motion.json')


def services(db,take):
    return list(db.execute('SELECT slot,service_s FROM service WHERE take_id=? ORDER BY slot',(take,)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    args=p.parse_args()
    if args.until and args.until.tzinfo is None:
        p.error('deadline requires UTC offset')
    def stop():
        return (any((d/'STOP').exists() for d in [args.output,args.output.parent,*args.stop_dir])
                or args.until is not None and datetime.now(timezone.utc)>=args.until)
    if stop():
        raise SystemExit('stopped')
    cv2.setNumThreads(1)
    db=sqlite3.connect(args.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        config=json.loads(db.execute("SELECT value FROM metadata WHERE key='replay'").fetchone()[0])
        config.pop('order_sha256')
        if fingerprint()!=config:
            raise ValueError('replay code or model has changed')
        args.output.mkdir()
        hashes={}
        for take,arm,source,shot,sky in db.execute("""
          SELECT id,profile,s.input_sha256,trajectory,weather FROM source_pairs s
          JOIN takes t ON id=take_id ORDER BY id"""):
            if stop():
                raise SystemExit('stopped')
            rows=services(db,take)
            slots=schedule(rows,True)
            if len(slots)==len(rows):
                continue
            choices=[x for x in args.pairs.glob(shot+'_'+sky+'_*')
                     if x.is_dir() and image_signature(x)==source]
            if len(choices)!=1:
                raise ValueError('cannot uniquely locate input pair')
            key=str(take)
            path=args.output/key
            result=replay(choices[0],path,arm,slots,source,stop)
            hashes[key]=dict(output=result,mask=identifier(sorted(slots)),source=source)
            print('Replayed',take,len(slots),'of',len(rows),flush=True)
        if stop():
            raise SystemExit('stopped')
        write_once(args.output/'manifest.json',dict(protocol='latest_only_v1',takes=hashes,
                   database=digest(args.database),implementation=digest(Path(__file__))))
    finally:
        db.close()


if __name__=='__main__':
    main()
