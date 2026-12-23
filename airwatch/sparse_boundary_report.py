"""Check the linked, signed 1 Hz measurements with velocity bias controls."""
import argparse
import csv
import gzip
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .sparse_support_report import summarize,digest,table,ROOT,METRICS,read

OUT = METRICS/'boundary_930'


def build(raw):
    results = []
    for method in ('direction','boundary'):
        summary = summarize(raw,384,method=='boundary')
        results.extend(dict(method=method,**r) for r in csv.DictReader(StringIO(summary.decode())))
    return table(results,list(results[0]))


def audit(folder=OUT):
    raw = gzip.decompress((folder/'observations.jsonl.gz').read_bytes())
    summary = (folder/'summary.csv').read_bytes().replace(b'\r\n',b'\n')
    meta = read(folder/'manifest.json')
    if (meta['observations']!=digest(raw) or meta['summary']!=digest(summary) or build(raw)!=summary):
        raise ValueError('changed boundary study')
    print('Verified boundary scenarios',len(raw.splitlines())*6)


def publish(source,dest):
    if dest.exists():
        raise FileExistsError(dest)
    raw = gzip.decompress(source.read_bytes())
    summary = build(raw)
    code = ['airwatch/'+f+'.py' for f in ('sparse_motion','sparse_trials','sparse_support',
          'support_trials','sparse_boundary','boundary_trials')]+['docs/BOUNDARY_PLAN.md']
    meta = dict(observations=digest(raw),summary=digest(summary),
                sources={k:digest((ROOT/k).read_bytes().replace(b'\r\n',b'\n')) for k in code})
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/'boundary'
        folder.mkdir()
        (folder/'observations.jsonl.gz').write_bytes(gzip.compress(raw,mtime=0))
        (folder/'summary.csv').write_bytes(summary)
        (folder/'manifest.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n',encoding='utf8')
        audit(folder)
        folder.rename(dest)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--publish',nargs=2,type=Path,metavar=('REPLAY','DEST'))
    args = p.parse_args()
    if args.publish:
        publish(*args.publish)
    else:
        audit()
