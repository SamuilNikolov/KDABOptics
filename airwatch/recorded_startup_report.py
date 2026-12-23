"""Coverage, detections and paired timing changes by optical initialization policy."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay,recorded_region_report as baseline
from .recorded_startup_campaign import design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def collect(source,original,folder):
    plan,tasks,refs = design(source,original)
    if plan!=read(folder/'plan.json'):
        raise ValueError('different startup design or source')
    if any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items()):
        raise ValueError('changed optical input')
    def check(s,rows):
        validate(s,rows,refs[identifier(s)])
    for spec,rows in local_replay.collect(folder,tasks,check):
        yield from baseline.pair(spec,rows)


def changes(data):
    panels = defaultdict(list)
    ref = {(r['clip'],r['seed'],r['case'],r['method']):r for r in data}
    for r in data:
        for method in ('nominal','minimum'):
            b = ref[r['clip'],r['seed'],r['case'],method]
            a_hit,b_hit = [v['quiet'] and v['verified_s'] is not None for v in (r,b)]
            panels[r['case'],r['method'],method].append((a_hit,b_hit,
                r['verified_s']-b['verified_s'] if a_hit and b_hit else None))
    for (c,m,ref),pairs in sorted(panels.items()):
        common = [delta for a,b,delta in pairs if a and b]
        out = dict(case=c,method=m,reference=ref,windows=len(pairs),both=len(common),
                   gained=sum(a and not b for a,b,_ in pairs),lost=sum(b and not a for a,b,_ in pairs),
                   earlier=sum(x<0 for x in common),later=sum(x>0 for x in common))
        quantiles(out,'extra_s',common)
        yield out


def publish(source,original,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = list(collect(source,original,folder))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        paths = [dest/'summary.csv',dest/'changes.csv']
        table(paths[0],list(baseline.summarize(data)))
        table(paths[1],list(changes(data)))
        for path in paths:
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   windows=len(data),report=digest(Path(__file__)),aggregator=digest(Path(baseline.__file__)),
                   lf_tables={p.name:digest(p) for p in paths}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('original',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.source,args.original,args.folder,args.publish)
