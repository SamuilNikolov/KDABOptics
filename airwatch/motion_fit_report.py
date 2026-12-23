"""Check released steps with motion-normalized covariance against both earlier measurements."""
import argparse
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from flight import Fleet
from . import motion_noise as fit,noise_report as previous,precision_replay as prior,local_replay
from .check_archive import METRICS,read,rows,verify_files
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .score import table
from .step_report import quantiles


def station(fleet,spec,record,estimator=fit.estimate,methods=fit.METHODS):
    sim = prior.original
    meta,scenes = sim.prepare(fleet,spec,sim.TAG,'development')
    if any(record[k]!=v for k,v in meta.items()):
        raise ValueError('different station geometry')
    data = sim.scale_trials.profiles(dict(spec,source=sim.TAG),scenes)
    rows,labels = {},{}
    for p,s in data.items():
        d = sim.spatial(s,spec['sign'])
        for h in sim.DELAYS:
            x = sim.inputs(s,d,h)
            ref = record['profiles'][p][str(h)][prior.CHOICE]
            for a,b in prior.CASES:
                i,j = sim.CASES.index((a,b)),sim.ALL.index((a,b))
                time,code = ref['time'][i],ref['branch'][i]
                window = last = None
                if code in prior.STEPS:
                    last = int(np.argmin(abs(s.exposure-time)))
                    if abs(time-s.exposure[last])>1.e-7:
                        raise ValueError('different release')
                    window = (*prior.history(x,j,last),s.exposure[last+1-fit.LENGTH:last+1])
                rows[p,h,a,b] = time,code,window
                labels[p,h,a,b] = ref,i,s,d[j],last
    keys = [k for k,(_,_,v) in rows.items() if v is not None]
    vectors,prob = {},{}
    if keys:
        values,_,mixture = estimator(*(np.stack(z) for z in zip(*(rows[k][2] for k in keys),strict=True)))
        if tuple(values)!=tuple(methods):
            raise ValueError('incomplete model set')
        for i,k in enumerate(keys):
            vectors[k] = {m:v[i] for m,v in values.items()}
            prob[k] = float(mixture[i])
    for k,(t,code,_) in rows.items():
        ref,i,s,d,j = labels[k]
        quiet = not ref['early'] and ref['time'][0] is None
        if k in vectors:
            target = np.array([s.right[j]@d[j],np.cross(s.right[j],s.ray[j])@d[j]])
            results = {m:(round(float(np.linalg.norm(v-target)),7),bool(v@target>0.))
                       for m,v in vectors[k].items()}
            e,sign = results['linked']
            if abs(e-ref['error'][i])>1.e-6 or sign!=ref['aligned'][i]:
                raise ValueError('different reference estimate')
        else:
            results = dict.fromkeys(methods,(ref['error'][i],ref['aligned'][i]))
        yield k,quiet,t,code,results,prob.get(k)


def summary(entries):
    totals,values = defaultdict(Counter),defaultdict(list)
    for f,items in entries:
        for key,quiet,t,code,results,weight in items:
            base = results['aligned_average']
            old = quiet and base[1] and t<=2. and base[0]<=5.
            for m,counts,error in previous.archive.score(quiet,t,code,results):
                k = f,*key,m
                counts.update(added=counts['accurate'] and not old,removed=old and not counts['accurate'])
                totals[k].update(counts)
                if error is not None:
                    values[k,'error'].append(error)
                    values[k,'weight'].append(weight)
    for k,x in sorted(totals.items()):
        family,profile,delay,a,b,m = k
        row = dict(family=family,profile=profile,delay_ms=delay,axis=a,size=b,method=m,**x)
        for field in ('error','weight'):
            quantiles(row,field,values[k,field])
        yield row


def reconcile(data,refdata):
    counts = previous.archive.COUNTS
    original = {(*previous.key(r),r['method']):r for r in refdata}
    expected = {(f,p,h,a,b,m) for f,p,h,(a,b),m in product(('circuit','maneuver'),
        prior.original.PROFILES,prior.original.DELAYS,prior.CASES,fit.METHODS)}
    total = 0
    weights = {}
    for r in data:
        k = (*previous.key(r),r['method'])
        if k not in expected:
            raise ValueError('unexpected measurement')
        expected.remove(k)
        x = {a:int(r[a]) for a in (*counts,'added','removed','error_n','weight_n')}
        same = k in original
        reference = original[k] if same else original[(*k[:-1],'linked')]
        fields = (*counts,'error_n') if same else ('stations','raw','quiet','jump','level','block','level_accurate','error_n')
        if any(int(reference[f])!=x[f] for f in fields):
            raise ValueError('changed reference decisions or availability')
        if same and any(str(r[a] or '')!=str(reference[a] or '') for a in ('error_p50','error_p95')):
            raise ValueError('changed reference errors')
        for name,g,l in [('linked','gained','lost'),('aligned_average','added','removed')]:
            y = int(original[(*k[:-1],name)]['accurate'])
            if (x[g]-x[l]!=x['accurate']-y or x[g]>x['accurate']-x['level_accurate']
                    or x[l]>y-x['level_accurate'] or x[g]+x[l]>x['error_n']
                    or y+x[g]>x['stations'] or k[-1]==name and (x[g] or x[l])):
                raise ValueError('unpaired comparison')
        if (min(x.values())<0 or x['weight_n']!=x['error_n']
                or x['better']+x['worse']+x['tie']!=x['error_n']
                or not x['accurate']-x['level_accurate']<=x['step_correct']<=x['error_n']
                or not x['accurate']<=x['prompt']<=x['signed']<=min(x['quiet'],x['raw'])):
            raise ValueError('invalid counts')
        for f,limit in [('error',1.e6),('weight',1.)]:
            pair = r[f+'_p50'],r[f+'_p95']
            if (x['error_n'] and not 0<=float(pair[0])<=float(pair[1])<=limit
                    or not x['error_n'] and any(pair)
                    or f=='weight' and weights.setdefault(k[:-1],pair)!=pair):
                raise ValueError('invalid conditional summaries')
        total += x['stations']
    if expected:
        raise ValueError('incomplete results')
    return total


def audit(folder):
    ref = METRICS/'noise_915'
    previous.audit(ref)
    verify_files(folder)
    info = read(folder/'manifest.json')
    if (info['experiment']!='motion916' or info['split']!='development' or info['jobs']!=680
            or info['reference']!=read(ref/'manifest.json')['reference'] or info['jitter_s']!=fit.JITTER
            or info['methods']!=list(fit.METHODS) or info['policy']!=prior.CHOICE):
        raise ValueError('unexpected study metadata')
    return reconcile(rows(folder/'summary.csv'),rows(ref/'summary.csv'))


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
            yield spec['family'],station(fleet,spec,record)
    data = list(summary(entries()))
    if identifier(hashes)!=meta['rows']:
        raise ValueError('different earlier results')
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        file = folder/'summary.csv'
        table(file,data)
        file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
        paths = ('airwatch/motion_noise.py','airwatch/motion_fit_report.py','airwatch/noise_fit.py',
                 'airwatch/noise_report.py','airwatch/precision_replay.py','airwatch/precision_report.py',
                 'docs/MOTION_NOISE.md')
        write_once(folder/'manifest.json',dict(experiment='motion916',split='development',jobs=len(hashes),
                   policy=prior.CHOICE,methods=fit.METHODS,jitter_s=fit.JITTER,reference=meta['rows'],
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
        print('Verified',audit(METRICS/'motion_916'))
