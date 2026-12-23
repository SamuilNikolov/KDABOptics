"""Reconstruct and compare released steps against the verified Gate902 archive."""
import argparse
from collections import Counter,defaultdict
from itertools import product
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from flight import Fleet
from . import check_gate,local_replay
from .check_archive import METRICS,read,rows,verify_files
from .pass_protocol import fingerprint_file
from .precision_replay import original,precision,station,CASES,CHOICE,STEPS
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .score import table
from .step_report import quantiles

COUNTS = ('stations','quiet','raw','jump','level','block','signed','prompt','accurate','level_accurate',
          'step_correct','gained','lost','better','worse','tie')


def score(quiet,time,branch,methods):
    def flags(m):
        e,a = methods[m]
        signed = a and quiet
        prompt = signed and time<=2.
        return signed,prompt,prompt and e<=5.
    base = flags('linked')[-1]
    original_error = methods['linked'][0]
    for name,(error,_) in methods.items():
        signed,prompt,accurate = flags(name)
        measured = branch in STEPS and quiet
        yield name,dict(stations=1,quiet=quiet,raw=bool(branch),jump=branch==1,level=branch==2,block=branch==3,
                        signed=signed,prompt=prompt,accurate=accurate,level_accurate=accurate and branch==2,
                        step_correct=measured and error<=5.,gained=accurate and not base,lost=base and not accurate,
                        better=measured and error<original_error,worse=measured and error>original_error,
                        tie=measured and error==original_error),error if measured else None


def summary(entries):
    counts,errors = defaultdict(Counter),defaultdict(list)
    for f,results in entries:
        for key,quiet,t,code,methods in results:
            for method,out,x in score(quiet,t,code,methods):
                group = (f,*key,method)
                counts[group].update(out)
                if x is not None:
                    errors[group].append(x)
    for key,v in sorted(counts.items()):
        family,profile,delay,axis,size,method = key
        row = dict(family=family,profile=profile,delay_ms=delay,axis=axis,size=size,method=method,**v)
        quantiles(row,'error',errors[key])
        yield row


def reconcile(data,reference):
    expected = {(f,p,h,a,s,m) for f,p,h,(a,s),m in product(('circuit','maneuver'),
                original.PROFILES,original.DELAYS,CASES,precision.METHODS)}
    result = {}
    for r in data:
        k = r['family'],r['profile'],int(r['delay_ms']),r['axis'],int(r['size']),r['method']
        if k not in expected:
            raise ValueError('unexpected precision arm')
        expected.remove(k)
        x = result[k] = {label:int(r[label]) for label in (*COUNTS,'error_n')}
        n = x['stations']
        if (min(x.values())<0 or max(x.values())>n or x['raw']!=x['jump']+x['level']+x['block']
                or not x['level_accurate']<=x['accurate']<=x['prompt']<=x['signed']<=min(x['raw'],x['quiet'])
                or not x['accurate']-x['level_accurate']<=x['step_correct']<=x['error_n']<=x['jump']+x['block']
                or x['better']+x['worse']+x['tie']!=x['error_n']
                or x['error_n'] and not 0<=float(r['error_p50'])<=float(r['error_p95'])<1.e6
                or not x['error_n'] and (r['error_p50'] or r['error_p95'])):
            raise ValueError('invalid precision inventory')
    if expected:
        raise ValueError('missing precision arms')
    for k,x in result.items():
        ref = reference[k[:-1]]
        linked = result[(*k[:-1],'linked')]
        if (any(x[a]!=int(ref[a]) for a in ('stations','quiet','raw','jump','level','block','level_accurate'))
                or any(linked[a]!=int(ref[a]) for a in ('signed','prompt','accurate'))
                or x['error_n']!=linked['error_n'] or x['accurate']-linked['accurate']!=x['gained']-x['lost']
                or x['gained']>x['accurate'] or x['lost']>linked['accurate']
                or x['gained']+x['lost']>x['error_n'] or x['accurate']+x['lost']>x['stations']
                or k[-1]=='linked' and (x['gained'] or x['lost'] or x['tie']!=x['error_n'])):
            raise ValueError('different original outcomes or invalid pairs')
    return sum(x['stations'] for x in result.values())


def audit(folder):
    old = METRICS/'gate_902'
    check_gate.audit('shifts',old)
    verify_files(folder)
    ref = {(r['family'],r['profile'],int(r['delay_ms']),r['axis'],int(r['size'])):r
           for r in rows(old/'summary.csv') if r['method']==CHOICE}
    meta = read(folder/'manifest.json')
    if (meta['split']!='development' or meta['policy']!=CHOICE or meta['jobs']!=680
            or meta['reference']!=read(old/'manifest.json')['rows']):
        raise ValueError('different source')
    return reconcile(rows(folder/'summary.csv'),ref)


def publish(source,out):
    meta = read(METRICS/'gate_902'/'manifest.json')
    if out.exists() or meta['plan']!=read(source/'plan.json') or meta['plan']!=original.design():
        raise ValueError('existing output or different development inputs')
    fleet = Fleet()
    hashes = []
    def entries():
        for s,r in local_replay.collect(source,list(original.tasks()),original.validate):
            hashes.append(identifier([s,r]))
            yield s['family'],station(fleet,s,r)
    data = list(summary(entries()))
    if identifier(hashes)!=meta['rows']:
        raise ValueError('different archived releases')
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        file = folder/'summary.csv'
        table(file,data)
        file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
        files = ('airwatch/step_precision.py','airwatch/precision_replay.py','airwatch/precision_report.py',
                 'docs/STEP_PRECISION.md')
        write_once(folder/'manifest.json',dict(split='development',jobs=len(hashes),policy=CHOICE,
                   reference=meta['rows'],code={f:fingerprint_file(PROJECT/f) for f in files},
                   lf_tables={file.name:digest(file)}))
        print('Verified',audit(folder))
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--publish',type=Path)
    a = p.parse_args()
    if bool(a.publish)!=bool(a.source):
        p.error('provide both --source and --publish to rebuild')
    if a.publish:
        publish(a.source,a.publish)
    else:
        print('Verified',audit(METRICS/'precision_914'))
