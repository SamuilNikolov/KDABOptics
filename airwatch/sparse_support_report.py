"""Recompute optical direction support tables from small archived outcomes."""
import argparse
from collections import defaultdict
import gzip
from itertools import product
import json
from math import isfinite
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .check_archive import METRICS,read
from .freshness_report import SOURCE,digest,table,ROOT

OUT = METRICS/'support_929'
PROFILES = ('late','late100','late050','jitter100','speed_bias','noisy100','wrong100','outside')
SHIFTS = dict(clean=0,side25=0,forward25=25,back25=-25,forward50=50,back50=-50)


def summarize(raw,start=256,boundary=False):
    expected = set(product(range(start,start+8),read(SOURCE)['plan']['clips'],PROFILES))
    groups = defaultdict(list)
    for line in raw.splitlines():
        item = json.loads(line)
        label = item['seed'],item['clip'],item['profile']
        if label not in expected or set(item['data'])!=set(SHIFTS):
            raise ValueError('invalid block or repeat')
        expected.remove(label)
        if start==384:
            for key,values in item['data'].items():
                for v in values:
                    if len(v)!=7 or v[0]!=3 or type(v[-1]) is not bool:
                        raise ValueError('invalid boundary decision')
                item['data'][key] = [v[:-1] for v in values if not boundary or v[-1]]
        for case,seq in item['data'].items():
            previous = -7.
            for n,x,v,t,early,identity in seq:
                if (n not in (2,3,4) or not isfinite(x) or not isfinite(v) or not previous<=t<=9.
                        or early not in (0,1) or identity not in ('verified','wrong','unknown')):
                    raise ValueError('invalid directional observation')
                previous = t
        settings = [(3,3)] if start==384 else product((2,3,4),(2,3,4,6))
        for n,threshold in settings:
            hits = {k:next((r for r in seq if r[0]==n and r[1]>threshold),None)
                    for k,seq in item['data'].items()}
            for k,value in hits.items():
                groups[label[2],n,threshold,k].append((value,hits['clean']))
    if expected:
        raise ValueError('missing directions')
    output = []
    for (p,n,h,k),pairs in sorted(groups.items()):
        v = SHIFTS[k]
        positive = [r for r,c in pairs if r]
        good = [r for r,c in pairs if r and not c and not r[4] and r[5]=='verified' and r[2]*v>0.]
        errors = [abs(r[2]-v) for r in good]
        output.append(dict(profile=p,count=n,threshold_m=h,case=k,n=len(pairs),responses=len(positive),
                           controls=sum(bool(c) for r,c in pairs),early=sum(r[4] for r in positive),
                           identity_unverified=sum(r[5]!='verified' for r in positive),
                           opposite=sum(v*r[2]<0 for r in positive),correct=len(good),
                           within5m=sum(x<=5. for x in errors),
                           delay_s_p50=round(median(r[3] for r in good),4) if good else ''))
    return table(output,list(output[0]))


def build(raw):
    summary = summarize(raw)
    return summary,dict(observations=digest(raw),summary=digest(summary))


def audit(folder=OUT):
    raw = gzip.decompress((folder/'observations.jsonl.gz').read_bytes())
    data,hashes = build(raw)
    if (read(folder/'manifest.json')['hashes']!=hashes or
            data!=(folder/'summary.csv').read_bytes().replace(b'\r\n',b'\n')):
        raise ValueError('changed support results')
    print('Verified directional scenarios',len(raw.splitlines())*6)


def publish(source,dest):
    if dest.exists():
        raise FileExistsError(dest)
    raw = gzip.decompress(source.read_bytes())
    summary,hashes = build(raw)
    names = ('airwatch/sparse_motion.py','airwatch/sparse_trials.py','airwatch/sparse_support.py',
             'airwatch/support_trials.py','docs/SUPPORT_PLAN.md')
    manifest = dict(hashes=hashes,sources={k:digest((ROOT/k).read_bytes().replace(b'\r\n',b'\n')) for k in names})
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/'support'
        folder.mkdir()
        (folder/'observations.jsonl.gz').write_bytes(gzip.compress(raw,mtime=0))
        (folder/'summary.csv').write_bytes(summary)
        (folder/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n',encoding='utf8')
        audit(folder)
        folder.rename(dest)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',nargs=2,type=Path,metavar=('REPLAY','DEST'))
    args = parser.parse_args()
    if args.publish:
        publish(*args.publish)
    else:
        audit()
