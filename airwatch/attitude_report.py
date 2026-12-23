"""Summarize weather and attitude replays, including missed and unverified comparisons."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import attitude_weather as study,local_replay
from .check_attitude import audit,scopes
from .pass_protocol import fingerprint_file
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def score(data):
    controls,nominal = {},{}
    for r in data:
        condition,field,amount = r['condition'],r['field'],r['amount']
        k = field,r['method'],r['threshold']
        if not amount:
            controls[condition,k] = r
        c = controls[condition,k]
        quiet = not c['early'] and c['alert_index'] is None
        paired = bool(quiet and r['aligned'] and c['verified_mask'] & (1<<r['alert_index']))
        signed = bool(paired and r['response']*r['expected']>0)
        prompt = bool(signed and r['alert_s']<=2.)
        accurate = bool(prompt and r['first_error']<=amount*.25)
        if condition=='nominal':
            nominal[k,amount] = accurate
        base = nominal[k,amount]
        out = dict(stations=1,votes=r['votes'],verified_votes=r['verified_votes'],
                   available=bool(r['verified_votes']),early=r['early'],quiet=quiet,
                   raw=r['alert_index'] is not None,history=r['provisional'],
                   verified=r['verified'],aligned=r['aligned'],paired=paired,signed=signed,
                   prompt=prompt,accurate=accurate,history_accurate=accurate and r['provisional'],
                   gained=accurate and not base,lost=base and not accurate)
        yield (condition,field,amount,r['method'],r['threshold']),out,r


def summary(entries,plan):
    counts,values = defaultdict(Counter),defaultdict(list)
    for spec,records in entries:
        labels = tuple(scopes(plan['arms'][spec['clip']]))
        for k,out,r in score(records):
            for s in labels:
                key = (s,*k)
                counts[key].update({field:int(v) for field,v in out.items()})
                if out['signed']:
                    values[key,'time'].append(r['alert_s'])
                    values[key,'error'].append(r['first_error'])
    for key,x in sorted(counts.items()):
        s,c,k,a,m,v = key
        out = dict(scope=s,condition=c,field=k,amount=a,method=m,threshold=v,**x)
        for field in ('time','error'):
            quantiles(out,field,values[key,field])
        yield out


def publish(source,folder,out):
    plan,jobs = study.design(source)
    if out.exists() or read(folder/'plan.json')!=plan:
        raise ValueError('existing archive or different plan')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('different source')
    hashes = []
    def entries():
        for spec,record in local_replay.collect(folder,jobs,study.validate):
            hashes.append(identifier([spec,record]))
            yield spec,record
    data = list(summary(entries(),plan))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(hashes),jobs=len(hashes),
                   report=fingerprint_file(Path(__file__)),lf_tables={path.name:digest(path)}))
        print('Verified',audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.folder,a.publish)
