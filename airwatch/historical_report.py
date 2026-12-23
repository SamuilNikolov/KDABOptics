"""Evaluate provisional comparisons separately from ordinary aircraft attribution."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import historical_trials as experiment,refit_camera,local_replay
from .block_camera_report import score
from .check_historical import audit,MODES
from .check_archive import METRICS,read,verify_files
from .reserve_protocol import identifier,digest,write_once
from .score import table
from .step_report import quantiles


def earlier(entries,refits,c):
    result = score(entries,c,experiment.POLICY)
    prev = entries[c]['methods'][experiment.POLICY]['first']
    early = entries[c]['methods'][experiment.POLICY]['early']
    if c in refit_camera.CASES:
        refit = refits[c]
        fit = refit.get('fit',{})
        linked = fit.get('linked')
        if (refit['state']=='checked')!=result['checked'] or refit.get('original') and refit['original']!=prev:
            raise ValueError('changed reference link')
    else:
        linked = None
    return dict(old_raw=result['raw'],old_wrong=result['wrong'],old_unknown=result['unknown'],
                old_checked=result['checked'],old_early=early,old_accurate=result['accurate'],
                old_refit=bool(linked and linked['aligned'] and linked['error']<=5. and prev['time']<=2.))


def evaluate(data,reference,c,mode):
    row = data[c]
    a = row['first']
    ctrl = data['noisy']
    quiet = ctrl['ready'] and not ctrl['early'] and ctrl['first'] is None
    recent = bool(a and a['count']>=3 and a['age']<=2.)
    evidence = a if mode=='initial' else a and a['refit']
    raw = bool(a)
    retained = bool(evidence and a['count'] and (mode!='recent' or recent))
    checked = retained and quiet and a['quality']=='verified'
    signed = checked and evidence['aligned']
    prompt = signed and a['time']<=2.
    accurate = prompt and evidence['error']<=5.
    contested = bool(a and a['competition'] is not None)
    out = dict(stations=1,**reference,ready=row['ready'],quiet=quiet,early=row['early'],
               raw=raw,competed=contested,competing=bool(a and a['support']=='competing'),
               unknown=bool(a and a['quality']=='unknown'),wrong=bool(a and a['quality']=='wrong'),
               retained=retained,provisional=retained and a['provisional'],
               kept_wrong=retained and a['quality']=='wrong',
               kept_unknown=retained and a['quality']=='unknown',
               checked=checked,signed=signed,prompt=prompt,accurate=accurate,
               provisional_accurate=accurate and a['provisional'],
               competitor_accurate=accurate and contested,
               restored=checked and reference['old_unknown'],
               gained=accurate and not reference['old_accurate'],
               lost=reference['old_accurate'] and not accurate,
               refit_gained=accurate and not reference['old_refit'],
               refit_lost=reference['old_refit'] and not accurate)
    stats = dict(error=evidence['error'],time=a['time'],age=a['age']) if signed else None
    return out,stats


def panels(entries,refs,refits):
    totals = defaultdict(Counter)
    values = defaultdict(list)
    for s,rows in entries:
        k = identifier(s)
        for c in experiment.CASES:
            prev = earlier(refs[k],refits[k],c)
            for mode in MODES:
                result,stats = evaluate(rows,prev,c,mode)
                for scope in ('all',*s['clip'].rsplit('_',2)):
                    key = scope,s['profile'],c,mode
                    totals[key].update(result)
                    if stats:
                        values[key].append(stats)
    for key,r in sorted(totals.items()):
        sc,p,c,m = key
        row = dict(scope=sc,profile=p,case=c,method=m,**r)
        for k in ('time','error','age'):
            quantiles(row,k,[a[k] for a in values[key]])
        yield row


def publish(root,out):
    folder = root/'Historical900'
    src,archive = root/'Cadence836',root/'Block891'
    plan,jobs,refs = experiment.design(src,archive)
    if plan!=read(folder/'plan.json') or out.exists():
        raise ValueError('changed source or existing tables')
    base = METRICS/'refit_896'
    verify_files(base)
    prev = read(base/'manifest.json')
    directory = root/'Refit896'
    _,schedule,_ = refit_camera.design(src,archive)
    if prev['plan']!=read(directory/'plan.json'):
        raise ValueError('changed earlier refit')
    refits = {identifier(s):r for s,r in local_replay.collect(directory,schedule,refit_camera.validate)}
    if identifier([identifier([s,refits[identifier(s)]]) for s in schedule])!=prev['rows']:
        raise ValueError('unverified earlier estimates')
    hashes = []
    def entries():
        for s,row in local_replay.collect(folder,jobs,experiment.validate):
            hashes.append(identifier([s,row]))
            yield s,row
    panel = list(panels(entries(),refs,refits))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,panel)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(hashes),jobs=len(hashes),
            reference=prev['rows'],report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        print('Verified',audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.publish)
