"""Build and check the local development / replication feature caches."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import time

from .age_evidence import KEYS,reduce_rows
from .age_replication import SETS,plan,read
from .age_transfer_trials import CONDITIONS,SIGNS
from .revision_trials import clips

SOURCES = ('age_bridge','age_exposures','age_profile','age_evidence')
ARMS = {'age','spatial','control'}


def fingerprints():
    return {m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in SOURCES}


def validate(rows,split):
    role,start,n = SETS[split]
    expected = {(seed,name,c,d,h) for seed in range(start,start+n) for name in clips(role)
                for c in CONDITIONS for d in SIGNS for h in (0.,3.5)}
    for r in rows:
        tag = tuple(r[k] for k in ('seed','name','case','direction','horizon'))
        if tag not in expected or set(r['observed'])!=ARMS or set(r['eligible'])!=ARMS:
            raise ValueError('wrong split, duplicate or missing arms')
        expected.remove(tag)
        for k,x in r['observed'].items():
            if type(r['eligible'][k])!=bool or (r['eligible'][k] and x is None):
                raise ValueError('invalid eligibility')
            if x is None:
                continue
            if (x['sign'] not in (-1,1) or not 0.<=x['signal']<=3. or
                    not 0.<=x['disagreement']<=3. or len(x['scores'])!=len(KEYS)
                    or not all(map(math.isfinite,x['scores']))):
                raise ValueError('invalid evidence')
    if expected:
        raise ValueError('incomplete cache')
    return rows


def load(path,split):
    data = json.loads(gzip.decompress(path.read_bytes()))
    if data['keys']!=list(KEYS) or data['source']!=fingerprints() or data['plan']!=plan():
        raise ValueError('incompatible features')
    return validate(data['rows'],split)


def build(folder,cache,out,split,deadline):
    def stop():
        return (time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
                or shutil.disk_usage(out.parent).free<12*1024**3)
    if stop() or out.exists():
        raise ValueError('check deadline, disk space, STOP and output file')
    sources = fingerprints()
    rows = list(reduce_rows(read(folder,split),cache,stop))
    validate(rows,split)
    if stop() or sources!=fingerprints():
        raise RuntimeError('stopped or source changed')
    raw = json.dumps(dict(keys=KEYS,source=sources,plan=plan(),rows=rows),allow_nan=False).encode()
    compressed = gzip.compress(raw,mtime=0)
    with out.open('xb') as f:
        f.write(compressed)
    print(split,len(rows),len(compressed))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=SETS,required=True)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    build(a.folder,a.cache,a.out,a.split,a.until.timestamp())
