"""Audit signed pose detection, nominal responses and paired changes at native resolution."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .pose_campaign import protocol,schedule,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def paired(spec,arm,rows):
    controls = {}
    for r in rows:
        key = r['field'],r['method'],r['threshold']
        if not r['amount']:
            controls[key] = r
        c = controls[key]
        quiet = c['alert_s'] is None and not c['early']
        common = c['verified_mask'] & r['verified_mask']
        comparison = bool(r['aligned'] and quiet and common & (1<<r['alert_index']))
        correct = bool(comparison and r['response']*r['expected']>0)
        yield dict(spec,actor=arm['actor'],phase=arm['phase'],coat=arm['coat'],width=arm['width'],
                   analyzer=arm['method'],quiet=quiet,common=bool(common),paired=comparison,
                   correct=correct,**r)


def collect(source,folder,partial=False):
    plan = read(folder/'plan.json')
    if dict(protocol(source,plan['repeats']),code=plan['code'])!=plan:
        raise ValueError('changed pose protocol')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('optical archive changed')
    out = []
    for spec,rows in local_replay.collect(folder,schedule(plan),validate,partial):
        out.extend(paired(spec,plan['arms'][spec['clip']],rows))
    return out


def aggregate(rows):
    out = dict(windows=len(rows),trajectories=len({(r['actor'],r['phase']) for r in rows}),
               views=len({r['clip'] for r in rows}),votes=sum(r['votes'] for r in rows),
               verified_votes=sum(r['verified_votes'] for r in rows),
               unavailable=sum(not r['verified_votes'] for r in rows),
               early=sum(r['early'] for r in rows),alerts=sum(r['alert_s'] is not None for r in rows),
               verified=sum(r['verified'] for r in rows),aligned=sum(r['aligned'] for r in rows),
               quiet=sum(r['quiet'] for r in rows),
               quiet_usable=sum(r['quiet'] and r['common'] for r in rows))
    estimable = [r for r in rows if r['eligible']]
    quantiles(out,'error',[r['error'] for r in estimable])
    if rows[0]['amount']:
        hits = [r for r in rows if r['paired']]
        out.update(paired=len(hits),correct_sign=sum(r['correct'] for r in hits),
                   within_quarter=sum(r['first_error']<=.25*r['amount'] for r in hits))
        quantiles(out,'first_error',[r['first_error'] for r in hits])
        quantiles(out,'first_s',[r['alert_s'] for r in hits])
        quantiles(out,'signed_estimate',[r['estimate']*(-1)**r['seed'] for r in estimable])
    return out


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        for scope in ('all',r['actor'],r['phase'],r['coat']):
            groups[scope,r['width'],r['analyzer'],r['field'],r['method'],r['threshold'],r['amount']].append(r)
    for (scope,width,analyzer,field,method,threshold,amount),rows in sorted(groups.items()):
        yield dict(scope=scope,width=width,analyzer=analyzer,field=field,method=method,
                   threshold=threshold,amount=amount,**aggregate(rows))


def paired_counts(pairs):
    """Compare directional hits across identical trials. Keep all paired denominator changes."""
    shared = [(a,b) for a,b in pairs if a['quiet'] and b['quiet'] and a['common'] and b['common']]
    def successful(r):
        return r['correct'] if r['amount'] else r['alert_s'] is not None or r['early']
    result = dict(windows=len(pairs),shared_usable=len(shared))
    for prefix,group in [('',pairs),('shared_',shared)]:
        for key,flags in [('a_only',(True,False)),('b_only',(False,True)),('both',(True,True)),
                          ('neither',(False,False))]:
            result[prefix+key] = sum((successful(a),successful(b))==flags for a,b in group)
    errors = [b['error']-a['error'] for a,b in pairs if a['eligible'] and b['eligible']]
    quantiles(result,'error_b_minus_a',errors)
    return result


def contrast(data):
    """Same report schedule and image exposure, varying only width, analyzer or paint."""
    groups = defaultdict(dict)
    for r in data:
        key = (r['field'],r['method'],r['threshold'],r['amount'],r['actor'],r['phase'],r['seed'])
        arm = r['width'],r['analyzer'],r['coat']
        if arm in groups[key]:
            raise ValueError('duplicate paired trial')
        groups[key][arm] = r
    panels = defaultdict(list)
    for key,arms in groups.items():
        if len(arms)!=20:
            raise ValueError('unbalanced matched views')
        for (w,m,c),a in arms.items():
            def add(label,b):
                panels[(*key[:4],label)].append((a,b))
            if w==1280:
                add('1280_to_1920_'+m,arms[1920,m,c])
            if m=='rank':
                add(f'rank_to_guarded_{w}',arms[w,'guarded',c])
            if c=='stock':
                for paint in ('repeat','white','blue','red'):
                    add(f'stock_to_{paint}_{w}_{m}',arms[w,m,paint])
    for (field,method,threshold,amount,label),rows in sorted(panels.items()):
        yield dict(comparison=label,field=field,method=method,threshold=threshold,
                   amount=amount,**paired_counts(rows))


def publish(source,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(source,folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        for name,fn in [('summary',summarize),('paired',contrast)]:
            path = dest/(name+'.csv')
            table(path,list(fn(data)))
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   windows=len(data),report=digest(Path(__file__)),
                   lf_tables={p.name:digest(p) for p in dest.glob('*.csv')}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.source,args.folder,args.publish)
    else:
        data = collect(args.source,args.folder,True)
        n = len(data)//6400
        print('Complete repeats',n)
        for r in summarize([r for r in data if r['seed']<n and r['threshold'] in (5.,50.)]):
            if r['scope']=='all' and r['analyzer']=='guarded' and r['amount'] in (0.,10.,100.):
                print(*(r.get(k,'-') for k in ('width','field','method','amount','windows','unavailable',
                                               'alerts','paired','correct_sign','error_p50')))
