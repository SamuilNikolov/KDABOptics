"""Reconcile a lag correction sweep against the complete Motion916 and Gate902 archives."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from flight import Fleet
from . import lag_sensitivity as timing,motion_fit_report as earlier,local_replay
from .check_archive import METRICS,read,rows,verify_files
from .pass_protocol import fingerprint_file
from .precision_report import score,COUNTS
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .score import table
from .step_report import quantiles

prior = earlier.prior


def assumptions(h):
    return sorted({*timing.DELAYS,*(h+d for d in timing.OFFSETS)})


def summarize(entries):
    counts,samples = defaultdict(Counter),defaultdict(list)
    for family,results in entries:
        for k,quiet,t,code,values,_ in results:
            h = k[1]
            bins = {ms:values[ms] for ms in assumptions(h)}
            # Reuse the original scorer, with the unadjusted Persistent vector
            # serving as the paired reference for every proposed correction.
            for ms,x,err in score(quiet,t,code,{'linked':values[0],**bins}):
                if ms=='linked':
                    continue
                key = family,*k,ms
                counts[key].update(x)
                if err is not None:
                    samples[key].append(err)
    for k,v in sorted(counts.items()):
        family,p,h,a,b,ms = k
        row = dict(family=family,profile=p,delay_ms=h,axis=a,size=b,assumed_ms=ms,bias_ms=ms-h,**v)
        quantiles(row,'error',samples[k])
        yield row


def reconcile(data,reference):
    def key(r):
        return r['family'],r['profile'],int(r['delay_ms']),r['axis'],int(r['size'])
    original = {key(r):r for r in reference if r['method']=='persistent'}
    expected = {(k,h) for k in original for h in assumptions(k[2])}
    total = 0
    for row in data:
        k,h = key(row),int(row['assumed_ms'])
        if (k,h) not in expected or int(row['bias_ms'])!=h-k[2]:
            raise ValueError('unexpected timing assumption')
        expected.remove((k,h))
        ref = original[k]
        x = {a:int(row[a]) for a in (*COUNTS,'error_n')}
        fixed = ('stations','raw','quiet','jump','level','block','level_accurate','error_n')
        if any(int(ref[a])!=x[a] for a in fixed):
            raise ValueError('changed availability')
        n = x['error_n']
        old = int(ref['accurate'])
        if (min(x.values())<0 or not x['accurate']<=x['prompt']<=x['signed']<=min(x['quiet'],x['raw'])
                or not x['accurate']-x['level_accurate']<=x['step_correct']<=n
                or x['better']+x['worse']+x['tie']!=n
                or x['gained']-x['lost']!=x['accurate']-old
                or x['gained']>x['accurate']-x['level_accurate'] or x['lost']>old-x['level_accurate']
                or x['gained']>x['better'] or x['lost']>x['worse']
                or x['gained']+old>n+x['level_accurate']):
            raise ValueError('inconsistent paired measurements')
        if (n and not 0<=float(row['error_p50'])<=float(row['error_p95'])<1.e6
                or not n and (row['error_p50'] or row['error_p95'])):
            raise ValueError('bad step quantiles')
        if not h and (x['tie']!=n or any(int(ref[a])!=x[a] for a in ('signed','prompt','accurate','step_correct'))
                      or any(str(ref[f])!=str(row[f]) for f in ('error_p50','error_p95'))):
            raise ValueError('different unadjusted estimate')
        total += x['stations']
    if expected:
        raise ValueError('missing lag assumptions')
    return total


def audit(folder):
    source = METRICS/'motion_916'
    earlier.audit(source)
    verify_files(folder)
    meta = read(folder/'manifest.json')
    if (meta['experiment']!='lag918' or meta['split']!='development' or meta['jobs']!=680
            or meta['reference']!=read(source/'manifest.json')['reference']
            or meta['policy']!=prior.CHOICE or meta['bank_ms']!=list(timing.BANK)):
        raise ValueError('unexpected reference')
    return reconcile(rows(folder/'summary.csv'),rows(source/'summary.csv'))


def publish(source,out):
    sim = prior.original
    meta = read(METRICS/'gate_902'/'manifest.json')
    if out.exists() or meta['plan']!=read(source/'plan.json') or meta['plan']!=sim.design():
        raise ValueError('different source or existing archive')
    fleet = Fleet()
    hashes = []
    def entries():
        for spec,record in local_replay.collect(source,list(sim.tasks()),sim.validate):
            hashes.append(identifier([spec,record]))
            yield spec['family'],earlier.station(fleet,spec,record,timing.estimate,timing.METHODS)
    data = list(summarize(entries()))
    if identifier(hashes)!=meta['rows']:
        raise ValueError('different earlier results')
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        file = folder/'summary.csv'
        table(file,data)
        file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
        paths = ('airwatch/lag_sensitivity.py','airwatch/lag_report.py','airwatch/motion_fit_report.py',
                 'airwatch/motion_noise.py','airwatch/noise_fit.py','airwatch/precision_report.py',
                 'airwatch/onset_refit.py','docs/LAG_SENSITIVITY.md')
        write_once(folder/'manifest.json',dict(experiment='lag918',split='development',jobs=len(hashes),
                   policy=prior.CHOICE,bank_ms=timing.BANK,reference=meta['rows'],
                   code={f:fingerprint_file(PROJECT/f) for f in paths},lf_tables={file.name:digest(file)}))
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
        print('Verified',audit(METRICS/'lag_918'))
