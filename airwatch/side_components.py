"""Disaggregate the camera gate's lateral response by clip, support, amount and direction."""
import argparse
from collections import Counter,defaultdict
import csv
from hashlib import sha256
from itertools import product
from math import atan2,degrees,hypot,isclose,isfinite,ceil
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import check_gate_camera as base
from .check_archive import METRICS,read,rows,verify_files

SOURCE = METRICS/'camera_905'
OUT = METRICS/'sides_925'
SIZES = (10,15,25,50)
STAGES = ('raw','signed','prompt','accurate')
FILES = ('outcomes.csv','summary.csv')
TARGETS = ('DA42','DA62')


def schedule(plan):
    return [dict(clip=c,seed=i,profile=p) for i,c,p in
            product(range(12),sorted(plan['clips']),base.PROFILES)]


def extract(folder,meta):
    from . import gate_camera,gate_camera_report,local_replay
    plan = meta['plan']
    if read(folder/'plan.json')!=plan:
        raise ValueError('different camera inputs')
    hashes = []
    for i,(spec,data) in enumerate(local_replay.collect(folder,schedule(plan),gate_camera.validate)):
        hashes.append(base.identifier([spec,data]))
        for size,a in product(SIZES,base.ASSOCIATIONS):
            c = f'side{size}'
            x,_ = gate_camera_report.score(data,c,a,'gate')
            first = data[c][a]['methods']['gate']['first']
            right = up = ''
            if x['prompt']:
                horizontal,vertical = first['target']
                if not isclose(horizontal,size*(-1)**spec['seed'],abs_tol=1e-6) or abs(vertical)>1e-6:
                    raise ValueError('expected pure signed lateral changes')
                right,up = first['value']
            yield dict(job=i,size=size,association=a,grade=sum(int(x[k]) for k in STAGES),
                       right=right,up=up)
    if base.identifier(hashes)!=meta['rows']:
        raise ValueError('different camera results')


def components(size,sign,right,up):
    if sign not in (1,-1) or size not in SIZES or not all(map(isfinite,(right,up))) or sign*right<=0.:
        raise ValueError('invalid prompt vector')
    along = sign*right
    angle = degrees(atan2(abs(up),along))
    error = hypot(along-size,up)
    return along,angle,error


def aggregate(items,plan,reference):
    jobs = schedule(plan)
    expected = set(product(range(len(jobs)),SIZES,base.ASSOCIATIONS))
    groups = defaultdict(list)
    totals = defaultdict(Counter)
    for r in items:
        k = i,size,a = int(r['job']),int(r['size']),r['association']
        if k not in expected:
            raise ValueError('unexpected release')
        expected.remove(k)
        spec = jobs[i]
        clip,p = spec['clip'],spec['profile']
        weather,phase,actor = clip.rsplit('_',2)
        grade = int(r['grade'])
        x = dict(stations=1,**{name:int(grade>=j) for j,name in enumerate(STAGES,1)})
        if grade not in range(5) or (grade<3 and (r['right']!='' or r['up']!='')):
            raise ValueError('invalid outcome')
        measures = None
        if grade>=3:
            up = float(r['up'])
            along,angle,error = components(size,(-1)**spec['seed'],float(r['right']),up)
            if (error<=5.)!=bool(x['accurate']):
                raise ValueError('different accuracy')
            measures = along,angle,abs(up)
            x.update(angle15=int(angle<=15.),under=int(along<size-5.),over=int(along>size+5.),
                     vertical=int(abs(up)>5.),both=int(abs(up)>5. and abs(along-size)>5.))
        for scope in ('all',weather,phase,actor):
            totals[scope,p,size,a].update({k:x[k] for k in ('stations',*STAGES)})
        scopes = ['all',clip,weather,phase,actor]
        if actor in TARGETS:
            scopes.extend(['diamonds',weather+'_diamonds'])
        for scope in scopes:
            for profile in ('all',p) if scope=='all' else ('all',):
                groups[scope,profile,size,a].append((x,measures))
    if expected:
        raise ValueError('missing releases')
    for r in reference:
        if r['method']!='gate' or r['case'] not in {f'side{s}' for s in SIZES}:
            continue
        t = totals.pop((r['scope'],r['profile'],int(r['case'][4:]),r['association']),None)
        if not t or any(int(r[k])!=v for k,v in t.items()):
            raise ValueError('different gate totals')
    if totals:
        raise ValueError('incomplete camera reference')
    for (s,p,d,a),values in sorted(groups.items()):
        t = Counter()
        for x,_ in values:
            t.update(x)
        row = dict(scope=s,profile=p,size=d,association=a)
        for k in ('stations',*STAGES,'angle15','under','over','vertical','both'):
            row[k] = t[k]
        row['combined'] = t['prompt']-t['accurate']-t['under']-t['over']-t['vertical']+t['both']
        for j,k in enumerate(('along_m','angle_deg','vertical_m')):
            sample = sorted(v[j] for _,v in values if v is not None)
            for q in (50,95):
                row[f'{k}_p{q}'] = round(sample[ceil(len(sample)*q/100)-1],5) if sample else ''
        yield row


def audit(folder=OUT):
    base.audit(SOURCE)
    verify_files(folder)
    src = read(SOURCE/'manifest.json')
    info = read(folder/'manifest.json')
    if (info['source']!=src['rows'] or info['experiment']!='sides925' or info['split']!='development'
            or set(info['lf_tables'])!=set(FILES)):
        raise ValueError('different side study')
    data = rows(folder/FILES[0])
    totals = aggregate(data,src['plan'],rows(SOURCE/'summary.csv'))
    if [{k:str(v) for k,v in r.items()} for r in totals]!=rows(folder/FILES[1]):
        raise ValueError('different component summary')
    return len(data)


def publish(source,out):
    if out.exists():
        raise FileExistsError(out)
    base.audit(SOURCE)
    src = read(SOURCE/'manifest.json')
    data = list(extract(source,src))
    summary = list(aggregate(data,src['plan'],rows(SOURCE/'summary.csv')))
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        hashes = {}
        for name,values in zip(FILES,(data,summary),strict=True):
            path = folder/name
            with path.open('x',encoding='utf8',newline='') as f:
                w = csv.DictWriter(f,fieldnames=list(values[0]),lineterminator='\n')
                w.writeheader()
                w.writerows(values)
            hashes[name] = sha256(path.read_bytes()).hexdigest()
        info = dict(experiment='sides925',split='development',source=src['rows'],lf_tables=hashes,
                    code=sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest())
        (folder/'manifest.json').write_text(json.dumps(info,sort_keys=True,indent=2)+'\n',encoding='utf8')
        print('Verified opportunities',audit(folder))
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--publish',type=Path)
    a = p.parse_args()
    if bool(a.source)!=bool(a.publish):
        p.error('use --source and --publish together')
    if a.source:
        publish(a.source,a.publish)
    else:
        print('Verified opportunities',audit())
