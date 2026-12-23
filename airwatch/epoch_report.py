"""Verify paired coverage, timing, precision and episode rates using standard Python."""
import argparse
from collections import defaultdict
import gzip
import json
from math import ceil,isfinite
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .check_archive import METRICS,read
from .freshness_report import design,digest,table,ROOT

OUT = METRICS/'epoch_931'
MODES = ('blind','bounded','old_joint','sensitive','gls','strict','step','support','clock_guard',
         'refine','joint_guard')
PROFILES = ('steady','cache','burst','async','drift','hidden','speed','rough','coarse')
LONG = ('receiver','coarse','rough','calibrated','speed','unmarked','held')
CODES = ('airwatch/epoch_shift.py','airwatch/epoch_trials.py','airwatch/epoch_endurance.py',
         'airwatch/freshness.py','airwatch/freshness_trials.py','airwatch/sparse_boundary.py',
         'docs/ENDURANCE_PLAN.md','docs/EPOCH_PLAN.md','flight.py')


def endpoint(case,ctrl,method,truth):
    hit = case.get(method)
    bad = method in ctrl
    ok = bool(hit and not bad and not hit[2] and hit[1]*truth>0 and hit[3] in ('report','verified'))
    return dict(controls=int(bad),responses=int(bool(hit)),early=int(bool(hit and hit[2])),
                opposite=int(bool(hit and hit[1]*truth<0)),
                identity_failed=int(bool(hit and hit[3] in ('unknown','wrong'))),
                signed=int(ok),within5=int(ok and abs(hit[1]-truth)<=5.),by3=int(ok and hit[0]<=3.),
                time=hit[0] if ok else None,error=abs(hit[1]-truth) if ok else None)


def compare(raw):
    groups = defaultdict(list)
    names = {n for i,n in design()}
    expected = {(seed,name,p) for seed in range(512,528) for name in names for p in PROFILES}
    checks = {}
    for line in raw.splitlines():
        block = json.loads(line)
        seed,name,p = block['seed'],block['clip'],block['profile']
        key = seed,name,p
        if key not in expected:
            raise ValueError('unpaired or duplicate study row')
        expected.remove(key)
        data = block['data']
        if set(data)!={'0','25','-25','50','-50'} or not 0<=block['released']<=block['delivered']<=16:
            raise ValueError('incomplete shift inventory')
        for case in data.values():
            for m,(t,v,e,i) in case.items():
                if (m not in MODES or not -8.5<=t<=block['observed'] or not isfinite(v)
                        or e not in (0,1) or (t<0 and e!=1) or i not in ('report','verified','wrong','unknown')):
                    raise ValueError('invalid first decision')
                if (m in ('old_joint','support','joint_guard'))==(i=='report'):
                    raise ValueError('wrong identity channel')
            if (('step' in case)!=('refine' in case) or
                    ('step' in case and not 0<=round(case['refine'][0]-case['step'][0],6)<=4.)
                    or ('support' in case and 'step' not in case)
                    or ('joint_guard' in case and 'support' not in case)):
                raise ValueError('invalid follow-up')
        if p!='burst':
            if checks.setdefault((name,seed),(block['delivered'],block['observed']))!=(block['delivered'],block['observed']):
                raise ValueError('changed deliveries')
        for s in (25,-25,50,-50):
            for m in MODES:
                x = endpoint(data[str(s)],data['0'],m,s)
                scope = 'crossing' if name.startswith('cross_') else 'kdab'
                groups[scope,p,s,m].append(x)
                if scope=='kdab':
                    groups[name.rsplit('_',1)[-1],p,s,m].append(x)
    if expected:
        raise ValueError('missing receiver results')
    rows = []
    for (scope,p,s,m),values in sorted(groups.items()):
        row = dict(scope=scope,profile=p,shift=s,method=m,n=len(values))
        for k in ('controls','responses','early','opposite','identity_failed','signed','within5','by3'):
            row[k] = sum(x[k] for x in values)
        for k in ('time','error'):
            a = sorted(x[k] for x in values if x[k] is not None)
            row[k+'_p50'] = round(median(a),4) if a else ''
            row[k+'_p95'] = round(a[ceil(.95*len(a))-1],4) if a else ''
        rows.append(row)
    return table(rows,list(rows[0]))


def episodes(times):
    return int(bool(times))+sum(b-a>10 for a,b in zip(times,times[1:]))


def endurance(raw):
    names = ('C172P','DA42','DA62','A320neo','B739','level15','level40','level70')
    expected = {(i,n,p) for i in range(32) for n in names for p in LONG}
    groups = defaultdict(list)
    for line in raw.splitlines():
        r = json.loads(line)
        n,p = r['name'],r['profile']
        key = r['seed'],n,p
        if key not in expected or r['length']!=(960 if n in ('A320neo','B739') else 600):
            raise ValueError('wrong duration or duplicate')
        expected.remove(key)
        if not 0<=r['eligible']<=r['released']<=r['length'] or set(r['episodes'])!={'sensitive','gls','strict','step','guard'}:
            raise ValueError('invalid eligibility')
        for m,times in r['episodes'].items():
            if times!=sorted(times) or not all(0<=t<=r['length'] for t in times) or len(times)>r['eligible']:
                raise ValueError('invalid chronology')
            for scope in ('all',n,'straight' if n.startswith('level') else 'circuit'):
                groups[scope,p,m].append((r['length'],r['released'],r['eligible'],len(times),episodes(times)))
    if expected:
        raise ValueError('missing endurance blocks')
    rows = []
    for (scope,p,m),items in sorted(groups.items()):
        duration,released,eligible,votes,total = map(sum,zip(*items))
        rows.append(dict(scope=scope,profile=p,method=m,hours=round(duration/3600.,4),
                         scheduled=duration,released=released,eligible=eligible,activations=votes,
                         episodes=total,per_hour=round(total*3600./duration,5)))
    return table(rows,list(rows[0]))


def artifacts(a,b):
    return {'replays.jsonl':a,'long.jsonl':b,'summary.csv':compare(a),'endurance.csv':endurance(b)}


def audit(folder=OUT):
    manifest = read(folder/'manifest.json')
    a,b = [gzip.decompress((folder/f).read_bytes()) for f in ('replays.jsonl.gz','long.jsonl.gz')]
    contents = artifacts(a,b)
    for key,v in contents.items():
        if key.endswith('.csv') and v!=(folder/key).read_bytes().replace(b'\r\n',b'\n'):
            raise ValueError('changed table '+key)
        if digest(v)!=manifest['hashes'][key]:
            raise ValueError('changed file '+key)
    print('Verified',len(a.splitlines())*5,'replays and',len(b.splitlines()),'endurance histories')


def publish(replays,long,out):
    if out.exists():
        raise FileExistsError(out)
    contents = artifacts(*[gzip.decompress(f.read_bytes()) for f in (replays,long)])
    info = dict(hashes={k:digest(v) for k,v in contents.items()},
                sources={k:digest((ROOT/k).read_bytes().replace(b'\r\n',b'\n')) for k in CODES})
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'results'
        folder.mkdir()
        for key,v in contents.items():
            if key.endswith('jsonl'):
                (folder/(key+'.gz')).write_bytes(gzip.compress(v,mtime=0))
            else:
                (folder/key).write_bytes(v)
        (folder/'manifest.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n',encoding='utf8')
        audit(folder)
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--publish',nargs=3,type=Path)
    args = p.parse_args()
    if args.publish:
        publish(*args.publish)
    else:
        audit()
