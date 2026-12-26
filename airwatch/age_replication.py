"""Generate disjoint two-direction development and replication timing draws."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

from flight import Fleet
from .age_transfer_trials import CONDITIONS,SIGNS,manifest as source,rows
from .freshness_trials import draw
from .latency_run import exclusive,save
from .revision_trials import clips

SETS = {'fit':('train',798003,54),'tune':('train',799002,36),'replicate':('test',800001,108)}


def plan():
    return dict(source(),age_replication=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest())


def read(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed replication design')
    role,first,n = SETS[split]
    for seed in range(first,first+n):
        expected = {(name,c,s) for name in clips(role) for c in CONDITIONS for s in SIGNS}
        for r in json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes())):
            expected.remove((r['name'],r['case'],r['direction']))
            if r['seed']!=seed or set(r['events'])!={'age','spatial','control'}:
                raise ValueError('invalid matched outcome')
            yield r
        if expected:
            raise ValueError('incomplete trial')


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        design = folder/'design.json'
        if design.exists() and json.loads(design.read_text())!=plan():
            raise ValueError('changed replication design')
        if not design.exists():
            save(design,plan())
        fleet = Fleet()
        for split,(role,first,n) in SETS.items():
            for seed in range(first,first+n):
                path = folder/f'{seed}.gz'
                if path.exists():
                    continue
                batch = []
                for name in clips(role):
                    if (time.time()>=deadline or (folder/'STOP').exists() or
                            (folder.parent/'STOP').exists() or shutil.disk_usage(folder).free<12*1024**3):
                        return
                    batch.extend(rows(draw(name,seed,cache,fleet),name,seed))
                tmp = path.with_suffix('.part')
                tmp.write_bytes(gzip.compress(json.dumps(batch,allow_nan=False).encode(),mtime=0))
                tmp.replace(path)
                print(split,seed,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    if args.until.tzinfo is None or not 0<args.until.timestamp()-time.time()<=36000.:
        parser.error('choose a UTC deadline within ten hours')
    run(args.cache,args.folder,args.until.timestamp())
