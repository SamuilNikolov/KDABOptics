"""Publish the separate and joint counts without treating motion channels as independent."""
import argparse
from collections import Counter,defaultdict
from itertools import product
from math import dist,hypot
from pathlib import Path
from tempfile import TemporaryDirectory

from . import check_closure as check,chord_campaign,closure_campaign,closure_trial,local_replay
from .check_archive import METRICS,read
from .pass_protocol import fingerprint_file
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def stats(row,base,ctrl,n,m,k):
    limit = check.LIMITS[n]
    x,y = row['measured'][n][m],row['expected'][n][m]
    internal = hypot(*x)>=limit
    def quiet(ref):
        return hypot(*ref['measured'][n][m])<limit
    r = row['optical'][k]
    ref = ctrl['optical'][k]
    s,v,t = r['status'],r['value'],row['target']
    verified = s=='verified'
    raw = v is not None and hypot(*v)>=2.
    flag = verified and raw
    control = ref['status']=='verified' and hypot(*ref['value'])<2.
    paired = control and flag
    counts = dict(windows=1,absent=s=='absent',unknown=s=='unknown',wrong=s=='wrong',verified=verified,
                  raw=raw,flag=flag,control=control,paired=paired,detected_accurate=paired and dist(v,t)<=1.,
                  internal=internal,internal_vs_base=internal and quiet(base),
                  internal_vs_position=internal and quiet(ctrl),internal_accurate=internal and dist(x,y)<=1.,
                  optical_only=flag and not internal,internal_only=verified and internal and not flag,
                  both=flag and internal,neither=verified and not flag and not internal,
                  unverified_internal=not verified and internal)
    values = dict(amount=hypot(*x),expected=hypot(*y),error=dist(x,y),optical_target=hypot(*t))
    if verified:
        values.update(optical_amount=hypot(*v),optical_error=dist(v,t))
    return counts,values


def summarize(entries):
    totals,values = defaultdict(Counter),defaultdict(list)
    for spec,rows in entries:
        index = {(r['position'],r['case']):r for r in rows}
        scopes = ('all',*spec['clip'].rsplit('_',2))
        for (p,c),row in index.items():
            for n,m,k in product(check.LIMITS,check.METHODS,check.SCALES):
                counts,metrics = stats(row,index['noisy','nominal'],index[p,'nominal'],n,m,k)
                for s in scopes if (n,m)==('20','endpoints') else ('all',):
                    key = s,p,c,n,m,k
                    totals[key].update(counts)
                    for name,value in metrics.items():
                        values[key,name].append(value)
    for key,cnt in sorted(totals.items()):
        s,p,c,n,m,k = key
        out = dict(scope=s,position=p,case=c,intervals=n,method=m,scale=k,**cnt)
        for field in check.MEASURES:
            quantiles(out,field,values[key,field])
        yield out


def publish(root,out):
    source,current,old = root/'Cadence836',root/'Closure909',root/'Chord880'
    plan,tasks = closure_campaign.design(source)
    baseline,prior = chord_campaign.design(source)
    meta = read(METRICS/'chord_880'/'manifest.json')
    if (out.exists() or read(current/'plan.json')!=plan or read(old/'plan.json')!=baseline
            or meta['plan']!=baseline or prior!=tasks
            or any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items())):
        raise ValueError('existing archive or different inputs')
    signatures,control = [],[]
    def entries():
        a = local_replay.collect(current,tasks,closure_trial.validate)
        b = local_replay.collect(old,prior,chord_campaign.validate)
        for (s,r),(key,ref) in zip(a,b,strict=True):
            if s!=key:
                raise ValueError('different paired job')
            closure_trial.match(r,ref)
            signatures.append(identifier([s,r]))
            control.append(identifier([key,ref]))
            yield s,r
    data = list(summarize(entries()))
    if identifier(control)!=meta['rows']:
        raise ValueError('different earlier receipts')
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,jobs=len(signatures),rows=identifier(signatures),
                   reference=meta['rows'],report=fingerprint_file(Path(__file__)),lf_tables={path.name:digest(path)}))
        print('Verified',check.audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.publish)
