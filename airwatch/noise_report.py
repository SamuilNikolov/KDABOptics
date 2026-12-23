"""Postprocess stored first releases with a covariance fit from the measured positions only."""
import argparse
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from flight import Fleet
from . import noise_fit as fit,precision_replay as prior,precision_report as archive,local_replay
from .check_archive import METRICS,read,rows,verify_files
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .score import table


def evaluate(releases,estimator=fit.estimate):
    """Each record supplies its earlier branch, time and, only for steps, measured histories."""
    keys = [key for key,(_,_,history) in releases.items() if history is not None]
    if not keys:
        return {}
    inputs = (np.stack(items) for items in zip(*(releases[k][2] for k in keys),strict=True))
    values,_,_ = estimator(*inputs)
    return {k:{m:v[i] for m,v in values.items()} for i,k in enumerate(keys)}


def score(releases,vectors,truth):
    for k,(t,code,history) in releases.items():
        quiet,err,direction,target = truth[k]
        if history is None:
            methods = {m:(err,direction) for m in fit.METHODS}
        else:
            methods = {}
            for m,x in vectors[k].items():
                e = float(np.linalg.norm(x-target))
                methods[m] = round(e,7),bool(x@target>0.)
            if abs(methods['linked'][0]-err)>1.e-6 or methods['linked'][1]!=direction:
                raise ValueError('different earlier measurement')
        yield k,quiet,t,code,methods


def station(fleet,spec,record):
    sim = prior.original
    meta,scenes = sim.prepare(fleet,spec,sim.TAG,'development')
    if any(meta[k]!=record[k] for k in meta):
        raise ValueError('different station')
    data = sim.scale_trials.profiles(dict(spec,source=sim.TAG),scenes)
    releases,labels = {},{}
    for profile,s in data.items():
        d = sim.spatial(s,spec['sign'])
        for h in sim.DELAYS:
            obs = sim.inputs(s,d,h)
            old = record['profiles'][profile][str(h)][prior.CHOICE]
            for a,b in prior.CASES:
                key = profile,h,a,b
                i = sim.CASES.index((a,b))
                j = sim.ALL.index((a,b))
                code,time = old['branch'][i],old['time'][i]
                history = None
                last = None
                if code in prior.STEPS:
                    last = int(np.argmin(abs(s.exposure-time)))
                    if abs(s.exposure[last]-time)>1.e-7:
                        raise ValueError('unexpected release')
                    history = (*prior.history(obs,j,last),s.exposure[last-fit.LENGTH+1:last+1])
                releases[key] = time,code,history
                labels[key] = s,d[j],last,old,i
    vectors = evaluate(releases)
    truth = {}
    for key,(s,d,j,old,i) in labels.items():
        target = None
        if j is not None:
            right = s.right[j]
            target = np.array([right@d[j],np.cross(right,s.ray[j])@d[j]])
        quiet = not old['early'] and old['time'][0] is None
        truth[key] = quiet,old['error'][i],old['aligned'][i],target
    yield from score(releases,vectors,truth)


def key(r):
    return r['family'],r['profile'],int(r['delay_ms']),r['axis'],int(r['size'])


def reconcile(data,previous):
    original = {(*key(r),r['method']):r for r in previous if r['method'] in ('linked','mixture')}
    expected = {(f,p,h,a,b,m) for f,p,h,(a,b),m in product(('circuit','maneuver'),
                prior.original.PROFILES,prior.original.DELAYS,prior.CASES,fit.METHODS)}
    total = 0
    for r in data:
        k = (*key(r),r['method'])
        if k not in expected:
            raise ValueError('duplicate or unknown noise fit')
        expected.remove(k)
        same = k in original
        ref = original[k] if same else original[(*key(r),'linked')]
        fields = (*archive.COUNTS,'error_n') if same else (
            'stations','quiet','raw','jump','level','block','level_accurate','error_n')
        if (any(int(r[n])!=int(ref[n]) for n in fields)
                or same and any(str(r[n] or '')!=str(ref[n] or '') for n in ('error_p50','error_p95'))):
            raise ValueError('baseline or support changed')
        x = {n:int(r[n]) for n in (*archive.COUNTS,'error_n')}
        linked = int(original[(*key(r),'linked')]['accurate'])
        if (min(x.values())<0 or not x['level_accurate']<=x['accurate']<=x['prompt']<=x['signed']
                <=min(x['quiet'],x['raw']) or x['better']+x['worse']+x['tie']!=x['error_n']
                or not x['accurate']-x['level_accurate']<=x['step_correct']<=x['error_n']
                or x['accurate']-linked!=x['gained']-x['lost'] or x['lost']>linked-x['level_accurate']
                or x['gained']>x['accurate']-x['level_accurate'] or x['gained']+x['lost']>x['error_n']
                or x['accurate']+x['lost']>x['stations']
                or x['error_n'] and not 0<=float(r['error_p50'])<=float(r['error_p95'])<1.e6
                or not x['error_n'] and (r['error_p50'] or r['error_p95'])):
            raise ValueError('unreconciled outcomes')
        total += x['stations']
    if expected:
        raise ValueError('missing outcomes')
    return total


def audit(folder):
    ref = METRICS/'precision_914'
    archive.audit(ref)
    verify_files(folder)
    info = read(folder/'manifest.json')
    if (info['experiment']!='noise915' or info['split']!='development' or info['jobs']!=680
            or info['reference']!=read(ref/'manifest.json')['reference']
            or info['policy']!=prior.CHOICE or info['models']!=[list(m) for m in fit.MODELS]):
        raise ValueError('unexpected covariance comparison')
    return reconcile(rows(folder/'summary.csv'),rows(ref/'summary.csv'))


def publish(source,out):
    sim = prior.original
    meta = read(METRICS/'gate_902'/'manifest.json')
    if out.exists() or meta['plan']!=read(source/'plan.json') or meta['plan']!=sim.design():
        raise ValueError('existing output or different development inputs')
    fleet = Fleet()
    hashes = []
    def entries():
        for s,r in local_replay.collect(source,list(sim.tasks()),sim.validate):
            hashes.append(identifier([s,r]))
            yield s['family'],station(fleet,s,r)
    data = list(archive.summary(entries()))
    if identifier(hashes)!=meta['rows']:
        raise ValueError('different archived releases')
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        file = folder/'summary.csv'
        table(file,data)
        file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
        files = ('airwatch/noise_fit.py','airwatch/noise_report.py','airwatch/step_precision.py',
                 'airwatch/precision_replay.py','airwatch/precision_report.py','docs/NOISE_FIT.md')
        write_once(folder/'manifest.json',dict(experiment='noise915',split='development',jobs=len(hashes),
                   policy=prior.CHOICE,models=fit.MODELS,reference=meta['rows'],
                   code={f:fingerprint_file(PROJECT/f) for f in files},lf_tables={file.name:digest(file)}))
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
        print('Verified',audit(METRICS/'noise_915'))
