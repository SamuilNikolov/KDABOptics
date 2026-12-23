"""Check native controls and score completed Full HD monochrome experiments."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .contrast_replay import MODES,ROOT,STORE,manifest
from .material_trials import COATS
from . import native_pair_audit
from .recordings import MODELS,read
from .reserve_audit import EXTRA,timing
from .reserve_protocol import identifier,digest,write_once
from .reserve_run import verified
from .score import table
from .track_audit import reference_scene
from .weather_campaign import lock
from .weather_fleet import measure,summary


def receipt(folder,plan):
    result = read(folder/'complete.json')
    if (result['sha256']!=identifier(result['data']) or read(folder/'plan.json')!=plan
            or result['data']['plan']!=identifier(plan)):
        raise ValueError('unverified plan or receipt')
    return result['data']['records']


def concordance(control,repeat):
    """Compare canonical outputs. Timing fields differ by design."""
    mismatches = labels = 0
    for a,b in zip(control,repeat,strict=True):
        if (a['frame'],a['t'])!=(b['frame'],b['t']):
            raise ValueError('control exposure mismatch')
        left,right = a['observations'],b['observations']
        mismatches += identifier(left)!=identifier(right)
        labels += [(o['track'],o['visual_model']) for o in left]!=[(o['track'],o['visual_model']) for o in right]
    return dict(frames=len(control),observation_differences=mismatches,label_or_track_differences=labels)


def checked(folder,native,plan):
    original = native_pair_audit.bind(native)
    if any(plan[k]!=original[k] for k in ('models','analyzer','runtime','environment')):
        raise ValueError('different control settings')
    runs = receipt(folder,plan)
    controls = receipt(native,original)
    if len(runs)!=80 or len(controls)!=80:
        raise ValueError('incomplete experiment')
    files,comparisons = {},[]
    for clip,source in sorted(plan['sources'].items()):
        full = clip+'_1920'
        if source!=original['sources'][full]:
            raise ValueError('control recordings differ')
        for mode in MODES:
            path = folder/f'{clip}_{mode}.json'
            key = dict(plan=identifier(plan),clip=clip,mode=mode)
            frames,checksum = verified(path,key)
            if len(frames)!=540 or runs.get(path.name)!=checksum:
                raise ValueError('incomplete or changed replay')
            files[clip,mode] = path,key,checksum
            if mode=='luma':
                base = native/f'{full}_guarded.json'
                data,h = verified(base,dict(plan=identifier(original),clip=full,method='guarded'))
                if controls.get(base.name)!=h:
                    raise ValueError('invalid control observations')
                comparisons.append(dict(clip=clip,**concordance(data,frames)))
    if len(files)!=80 or len(comparisons)!=20:
        raise ValueError('unexpected experiment design')
    return files,comparisons


def scenes(files,plan):
    for clip,source in sorted(plan['sources'].items()):
        group = {}
        for mode in MODES:
            path,key,expected = files[clip,mode]
            group[mode],actual = verified(path,key)
            if actual!=expected:
                raise ValueError('replay changed after validation')
        yield tuple(clip.split('_')),reference_scene(STORE/source['path']),group


def costs(samples):
    values = np.asarray(samples,float)
    if values.ndim!=2 or values.shape[1]!=2:
        raise ValueError('expected paired timing observations')
    result = timing(values.sum(axis=1))
    for column,prefix in zip(values.T,('filter','compute'),strict=True):
        stats = timing(column)
        result.update({prefix+'_'+k:stats[k] for k in ('ms50','ms95')})
    return result


def consistent(labels):
    """Measure all-finish success and repaint losses with the same two-stock controls across arms."""
    rows = []
    for actor,phase in sorted({(a,p) for a,p,_ in labels}):
        series = [labels[actor,phase,(1920,m)] for m in MODES]
        keys = series[0]['stock'].keys()
        if not keys or any(set(p)!=set(COATS) or any(x.keys()!=keys for x in p.values()) for p in series):
            raise ValueError('incomplete paint matrix')
        controls = {i for i in keys if all(p[k][i][0]=='correct' for k in ('stock','repeat') for p in series)}
        successful = [{i for i in keys if all(p[k][i][0]=='correct' for k in COATS)} for p in series]
        for mode,p,ok in zip(MODES,series,successful,strict=True):
            paint = Counter(p[k][i][0] for k in ('red','blue','white') for i in controls)
            rows.append(dict(actor=actor,phase=phase,method=mode,ticks=len(keys),all_correct=len(ok),
                             gained=len(ok-successful[0]),lost=len(successful[0]-ok),
                             any_wrong=sum(any(p[k][i][0]=='wrong' for k in COATS) for i in keys),
                             common_controls=len(controls),paint_correct=paint['correct'],
                             paint_wrong=paint['wrong'],paint_missed=paint['miss'],paint_abstained=paint['abstain']))
    return rows


def effects(series):
    """Isolate each factor with the other held constant, on the same exposures."""
    if len(series)!=4 or len(set(map(len,series)))!=1:
        raise ValueError('unaligned contrast treatments')
    for factor,base,variant in (('conversion',0,1),('conversion',2,3),('local',0,2),('local',1,3)):
        pairs = [(x[0],y[0]) for x,y in zip(series[base],series[variant],strict=True)]
        yield dict(factor=factor,baseline=MODES[base],variant=MODES[variant],projected=len(pairs),
                   gained=sum(a!='correct' and b=='correct' for a,b in pairs),
                   lost=sum(a=='correct' and b!='correct' for a,b in pairs),
                   new_wrong=sum(a!='wrong' and b=='wrong' for a,b in pairs),
                   removed_wrong=sum(a=='wrong' and b!='wrong' for a,b in pairs))


def compare(clips):
    groups = defaultdict(lambda:[[] for _ in MODES])
    timings,extra = defaultdict(list),defaultdict(Counter)
    labels,clocks = defaultdict(dict),{}
    confusion,errors,seen = Counter(),[],set()
    for case,scene,frames in clips:
        actor,phase,coat = case
        if case in seen or scene[1]!=actor or set(frames)!=set(MODES) or coat not in COATS:
            raise ValueError('unexpected or duplicate treatment')
        seen.add(case)
        scopes = [case,(actor,phase,'all'),('all','all',coat),('all','all','all')]
        shared = None
        for j,mode in enumerate(MODES):
            data = frames[mode]
            stamps = [(r['frame'],r['t']) for r in data]
            if clocks.setdefault((actor,phase),stamps)!=stamps:
                raise ValueError('unmatched paint exposures')
            links = []
            stats,obs = measure(scene,data,links_out=links)
            if shared is None:
                shared = sorted(obs)
            if shared!=sorted(obs) or any((i,actor) not in obs for i,t in stamps):
                raise ValueError('unmatched projections')
            predicted = {}
            for row in links:
                ref,value,role = row['reference'],row['visual'],row['match']
                if value!=row['prediction'] or value not in (None,*MODELS):
                    raise ValueError('unexpected visual override')
                if ref and value:
                    confusion[mode,role,ref,value] += 1
                    predicted[row['frame'],ref] = value
                if value and value!=ref:
                    errors.append(dict(actor=actor,phase=phase,coat=coat,method=mode,frame=row['frame'],
                                       track=row['track'],role=role,reference=ref,predicted=value))
            labels[actor,phase,(1920,mode)][coat] = {
                i:(obs[i,actor][0],predicted.get((i,actor))) for i,t in stamps}
            for scope in scopes:
                timings[scope,mode].extend((r['filter_ms'],r['compute_ms']) for r in data)
                extra[scope,mode].update({k:stats[k] for k in EXTRA})
                for i,ref in shared:
                    role = 'target' if ref==actor else 'secondary'
                    groups[scope,role][j].append(obs[i,ref])
    if not seen:
        raise ValueError('empty comparison')
    quality,processing,changes = [],[],[]
    for ((a,p,c),role),series in sorted(groups.items()):
        changes.extend(dict(actor=a,phase=p,coat=c,role=role,**r) for r in effects(series))
        for mode,data,stats in zip(MODES,series,summary(series),strict=True):
            pairs = [(x[0],y[0]) for x,y in zip(series[0],data,strict=True)]
            quality.append(dict(actor=a,phase=p,coat=c,role=role,method=mode,**stats,
                                gained=sum(x!='correct' and y=='correct' for x,y in pairs),
                                lost=sum(x=='correct' and y!='correct' for x,y in pairs)))
    for (scope,mode),samples in sorted(timings.items()):
        a,p,c = scope
        processing.append(dict(actor=a,phase=p,coat=c,method=mode,**costs(samples),**extra[scope,mode]))
    matrix = [dict(method=m,role=r,reference=x,predicted=y,count=n) for (m,r,x,y),n in sorted(confusion.items())]
    return dict(quality=quality,timing=processing,errors=errors,confusion=matrix,effects=changes,
                paint=native_pair_audit.paint_changes(labels),stability=consistent(labels))


def audit(folder,native):
    target = folder/'audit'
    if target.exists() or not all((f/'complete.json').is_file() for f in (folder,native)):
        raise ValueError('expected a completed experiment, completed control and fresh audit')
    plan = manifest()
    files,comparisons = checked(folder,native,plan)
    output = compare(scenes(files,plan))
    output['control'] = comparisons
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for key,values in output.items():
            if values:
                table(stage/(key+'.csv'),values)
        write_once(stage/'receipt.json',dict(source=digest(folder/'complete.json'),
                   control=digest(native/'complete.json'),plan=identifier(plan),
                   code={p.name:digest(p) for p in (Path(__file__),Path(native_pair_audit.__file__))},
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(target)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--control',default='NativePair811')
    args = parser.parse_args(argv)
    if not args.name.isidentifier() or not args.control.isidentifier():
        parser.error('use local development names')
    with lock('contrast_replay.lock'):
        result = audit(ROOT/args.name,ROOT/args.control)
        print('Frames different from native control',sum(r['observation_differences'] for r in result['control']))
        for section in ('quality','timing'):
            for row in result[section]:
                if row['actor']==row['coat']=='all':
                    print(row)


if __name__=='__main__':
    main()
