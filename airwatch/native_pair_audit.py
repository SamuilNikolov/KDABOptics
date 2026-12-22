"""Score completed native Diamond replays on matched exposures, with no report input."""
import argparse
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .capture_control import conditions
from .native_pair import (AIRFRAMES,ARMS,COATS,PASSES,ROOT,SIZES,STORE,bind,match,name,
                          schedule,verified)
from .recordings import MODELS,read
from .reserve_audit import EXTRA,timing
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .track_audit import reference_scene
from .weather_campaign import lock
from .weather_fleet import measure,summary


def checked(folder,plan):
    receipt = read(folder/'complete.json')
    token = identifier(plan)
    data = receipt['data']
    if receipt['sha256']!=identifier(data) or data['plan']!=token:
        raise ValueError('invalid native run receipt')
    files = {}
    for actor,phase,coat,edge,method in schedule():
        clip = name(actor,phase,coat,edge)
        key = dict(plan=token,clip=clip,method=method)
        path = folder/f'{clip}_{method}.json'
        frames,checksum = verified(path,key)
        if len(frames)!=540 or data['records'].get(path.name)!=checksum:
            raise ValueError('changed record or incomplete native replay')
        files[clip,method] = path,key,checksum
    if not files or len(files)!=len(data['records']):
        raise ValueError('unexpected native recording set')
    return files


def recordings(folder,plan):
    files = checked(folder,plan)
    for actor,phase in product(AIRFRAMES,PASSES):
        stock = {}
        for coat in COATS:
            group = {}
            for edge in SIZES:
                clip = name(actor,phase,coat,edge)
                source = STORE/plan['sources'][clip]['path']
                scene = reference_scene(source)
                info = conditions(read(source/'trial.json'))
                info.pop('diamond_paint',None)
                sample = scene[0],info
                if coat=='stock':
                    stock[edge] = sample
                else:
                    match((stock[edge],sample))
                for width,method in ARMS:
                    if width!=edge:
                        continue
                    path,key,expected = files[clip,method]
                    frames,checksum = verified(path,key)
                    if checksum!=expected:
                        raise ValueError('observations changed during scoring')
                    group[edge,method] = scene,frames
            yield (actor,phase,coat),group


def metadata(case,arm):
    actor,phase,coat = case
    edge,method = arm
    return dict(actor=actor,phase=phase,coat=coat,width=edge,method=method)


def analyze(case,group):
    actor = case[0]
    if set(group)!=set(ARMS):
        raise ValueError('expected both methods and both resolutions')
    stamps = None
    results = {}
    for arm in ARMS:
        scene,frames = group[arm]
        clock = [(f['frame'],f['t']) for f in frames]
        if scene[1]!=actor or (stamps is not None and clock!=stamps):
            raise ValueError('aircraft or exposure mismatch')
        stamps = clock
        links = []
        stats,obs = measure(scene,frames,links_out=links)
        labels = {}
        for r in links:
            label = r['visual']
            if r['prediction']!=label or label not in (None,*MODELS):
                raise ValueError('expected unmodified visual labels')
            if r['reference']:
                labels[r['frame'],r['reference']] = label
        if any((i,actor) not in obs for i,t in clock):
            raise ValueError('missing projected primary')
        base = results.get((arm[0],'rank'))
        if base and base['obs'].keys()!=obs.keys():
            raise ValueError('same sensor yielded inconsistent projections')
        results[arm] = dict(obs=obs,labels=labels,links=links,extra={k:stats[k] for k in EXTRA},
                            costs=[f['compute_ms'] for f in frames])
    return results


def paint_changes(labels):
    """Count matching ticks, including changes between the two stock recordings."""
    rows = []
    for (actor,phase,arm),coats in sorted(labels.items()):
        if set(coats)!=set(COATS) or any(c.keys()!=coats['stock'].keys() for c in coats.values()):
            raise ValueError('expected all five paints on the same primary exposures')
        stock,repeat = coats['stock'],coats['repeat']
        controls = {i for i,(_,v) in stock.items() if v==actor and repeat[i][1]==actor}
        for coat in COATS[1:]:
            data = coats[coat]
            outcomes = Counter(data[i][0] for i in controls)
            rows.append(dict(**metadata((actor,phase,coat),arm),ticks=len(stock),
                             type_changes=sum(v!=data[i][1] for i,(_,v) in stock.items()),
                             state_changes=sum(value!=data[i] for i,value in stock.items()),
                             both_stock_correct=len(controls),kept=outcomes['correct'],
                             wrong=outcomes['wrong'],missed=outcomes['miss'],abstained=outcomes['abstain']))
    return rows


def aggregate(clips):
    common = defaultdict(lambda:[[] for arm in ARMS])
    totals,extras = defaultdict(Counter),defaultdict(Counter)
    costs = defaultdict(list)
    labels = defaultdict(dict)
    errors,confusion = [],Counter()
    seen = set()
    for case,group in clips:
        if case in seen:
            raise ValueError('duplicate native clip')
        seen.add(case)
        actor,phase,coat = case
        scopes = [case,(actor,phase,'all'),('all','all',coat),('all','all','all')]
        results = analyze(case,group)
        shared = sorted(set.intersection(*(set(r['obs']) for r in results.values())))
        for j,arm in enumerate(ARMS):
            result = results[arm]
            labels[actor,phase,arm][coat] = {
                i:(state,result['labels'].get((i,ref)))
                for (i,ref),(state,_) in result['obs'].items() if ref==actor}
            for r in result['links']:
                ref,label,role = r['reference'],r['visual'],r['match']
                if ref and label:
                    confusion[arm,role,ref,label] += 1
                if label and ref!=label:
                    errors.append(dict(**metadata(case,arm),frame=r['frame'],track=r['track'],
                                       role=role,reference=ref,predicted=label))
            for scope in scopes:
                costs[scope,arm].extend(result['costs'])
                extras[scope,arm].update(result['extra'])
                for (i,ref),(state,_) in result['obs'].items():
                    role = 'target' if ref==actor else 'secondary'
                    totals[scope,arm,role][state] += 1
                for i,ref in shared:
                    role = 'target' if ref==actor else 'secondary'
                    common[scope,role][j].append(result['obs'][i,ref])
    if not seen:
        raise ValueError('empty experiment')
    coverage,paired,processing = [],[],[]
    for (scope,arm),ms in sorted(costs.items()):
        meta = metadata(scope,arm)
        processing.append(dict(**meta,**timing(ms),**extras[scope,arm]))
        for role in ('target','secondary'):
            counts = totals[scope,arm,role]
            coverage.append(dict(**meta,role=role,projected=sum(counts.values()),correct=counts['correct'],
                                 wrong=counts['wrong'],missed=counts['miss'],abstained=counts['abstain']))
    for (scope,role),series in sorted(common.items()):
        for j,(arm,row) in enumerate(zip(ARMS,summary(series),strict=True)):
            base = series[ARMS.index((1280,arm[1]))]
            pairs = [(a[0],b[0]) for a,b in zip(base,series[j],strict=True)]
            paired.append(dict(**metadata(scope,arm),role=role,**row,
                               gained=sum(a!='correct' and b=='correct' for a,b in pairs),
                               lost=sum(a=='correct' and b!='correct' for a,b in pairs)))
    matrix = [dict(width=arm[0],method=arm[1],role=role,reference=ref,predicted=label,count=n)
              for (arm,role,ref,label),n in sorted(confusion.items())]
    return dict(coverage=coverage,paired=paired,timing=processing,confusion=matrix,errors=errors,
                paint=paint_changes(labels))


def audit(folder):
    target = folder/'audit'
    if target.exists() or not (folder/'complete.json').is_file():
        raise ValueError('expected completed unaudited native replays')
    plan = bind(folder)
    output = aggregate(recordings(folder,plan))
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for key,values in output.items():
            if values:
                table(stage/(key+'.csv'),values)
        write_once(stage/'receipt.json',dict(plan=identifier(plan),source=digest(folder/'complete.json'),
                   audit=digest(Path(__file__)),tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(target)
    return output


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('use a local development name')
    with lock('native_pair.lock'):
        output = audit(ROOT/args.name)
        for section in ('paired','timing'):
            for row in output[section]:
                if row['actor']==row['coat']=='all':
                    print(row)
