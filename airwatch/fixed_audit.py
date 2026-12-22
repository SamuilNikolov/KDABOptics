"""Audit assignment, frame coverage and common-view angular errors after fixed camera replay."""
import argparse
from collections import Counter,defaultdict

from .fixed_replay import MODES,ROOT,plan,identity,verified,inventory,virtual,timing
from .recordings import read,MODELS,evaluation_labels
from .reserve_protocol import identifier,digest,write_once
from .score import table
from .track_audit import hull
from .weather_fleet import measure,summary


EXTRA = ('edge_calls','duplicate_calls','unexplained_calls','identity_changes')


def recordings(folder):
    from flight import Fleet
    spec = plan()
    token = identifier(spec)
    receipt = read(folder/'complete.json')
    if (spec!=read(folder/'plan.json') or token!=receipt['plan'] or len(receipt['records'])!=60
            or receipt['timing']!=digest(folder/'timing.csv')):
        raise ValueError('changed or incomplete fixed-camera experiment')
    checked = {}
    for actor,phase,coat,rec in inventory():
        group = {}
        fleet = Fleet().at(rec.scene)
        for mode in MODES:
            key = identity(token,mode,actor,phase,coat,rec)
            filename = f'{actor}_{phase}_{coat}_{mode}.json'
            frames,checksum = verified(folder/filename,key)
            if receipt['records'].get(filename)!=checksum or len(frames)!=540:
                raise ValueError('unexpected clip receipt')
            checked[filename] = checksum
            alt,_,_ = virtual(rec,mode)
            gt = {k:evaluation_labels(alt,actor=k,fleet=fleet,hull=hull(k)) for k in MODELS}
            group[mode] = ((alt,actor,gt),frames)
        yield (actor,phase,coat),group
    if checked!=receipt['records']:
        raise ValueError('inconsistent observation set')


def score_clip(key,group,*,modes=MODES):
    actor,phase,coat = key
    if not modes or len(set(modes))!=len(modes) or set(group)!=set(modes):
        raise ValueError('missing camera')
    errors,results = [],{}
    clock = None
    for mode in modes:
        (rec,target,gt),frames = group[mode]
        stamps = [(f['frame'],f['t']) for f in frames]
        if target!=actor or (clock is not None and clock!=stamps):
            raise ValueError('unmatched aircraft or exposure times')
        clock = stamps
        links = []
        stats,obs = measure((rec,actor,gt),frames,links_out=links)
        for r in links:
            if r['prediction']!=r['visual']:
                raise ValueError('unexpected visual override')
            if r['visual'] and r['visual']!=r['reference']:
                errors.append(dict(actor=actor,phase=phase,coat=coat,mode=mode,frame=r['frame'],
                                   track=r['track'],role=r['match'],reference=r['reference'],label=r['visual']))
        counts = Counter({k:stats[k] for k in EXTRA})
        counts['frames'] = len(frames)
        primary = {k:v for k,v in obs.items() if k[1]==actor}
        secondary = {k:v for k,v in obs.items() if k[1]!=actor}
        for i,_ in stamps:
            if (i,actor) not in primary:
                counts['partial' if gt[actor]['partial'][i] else 'outside'] += 1
        if mode=='resize' and len(primary)!=len(frames):
            raise ValueError('full-frame reference lost projected coverage')
        costs = [{k:f[k] for k in ('compute_ms','filter_ms')} for f in frames]
        results[mode] = (primary,secondary,counts,costs)
    return results,errors


def absolute(samples):
    c = Counter(status for status,_ in samples)
    if sum(c[k] for k in ('correct','wrong','miss','abstain'))!=len(samples):
        raise ValueError('invalid visual outcome')
    return dict(projected=len(samples),correct=c['correct'],wrong=c['wrong'],
                missed=c['miss'],abstained=c['abstain'])


def audit(clips,*,modes=MODES):
    """Use the first mode as the paired comparison baseline."""
    common = defaultdict(lambda:defaultdict(list))
    counts = defaultdict(Counter)
    samples,costs = defaultdict(list),defaultdict(list)
    errors,seen = [],set()
    for key,group in clips:
        if key in seen:
            raise ValueError('duplicate clip')
        seen.add(key)
        actor,phase,coat = key
        result,bad = score_clip(key,group,modes=modes)
        errors.extend(bad)
        scopes = [key,(actor,phase,'all'),('all','all',coat),('all','all','all')]
        for mode,(_,_,stats,ms) in result.items():
            for scope in scopes:
                counts[scope,mode].update(stats)
                costs[scope,mode].extend(ms)
        for j,role in enumerate(('target','secondary')):
            selected = sorted(set.intersection(*(set(result[m][j]) for m in modes)))
            for mode in modes:
                entries = result[mode][j]
                shared = [entries[k] for k in selected]
                for scope in scopes:
                    common[scope,role][mode].extend(shared)
                    samples[scope,role,mode].extend(entries.values())
    if not seen:
        raise ValueError('empty experiment')
    coverage,paired,processing = [],[],[]
    for (scope,mode),stats in sorted(counts.items()):
        actor,phase,coat = scope
        label = dict(actor=actor,phase=phase,coat=coat,mode=mode)
        primary = absolute(samples[scope,'target',mode])
        secondary = absolute(samples[scope,'secondary',mode])
        if primary['projected']+stats['partial']+stats['outside']!=stats['frames']:
            raise ValueError('inconsistent aperture counts')
        coverage.append(dict(**label,frames=stats['frames'],partial=stats['partial'],outside=stats['outside'],
                             **primary,**{'secondary_'+k:v for k,v in secondary.items()},
                             **{k:stats[k] for k in EXTRA}))
        processing.append(dict(**label,frames=stats['frames'],**timing(costs[scope,mode])))
    for ((actor,phase,coat),role),values in sorted(common.items()):
        series = [values[m] for m in modes]
        for mode,data in zip(modes,summary(series),strict=True):
            diffs = [(a[0],b[0]) for a,b in zip(series[0],values[mode],strict=True)]
            paired.append(dict(actor=actor,phase=phase,coat=coat,role=role,mode=mode,**data,
                               gained=sum(a!='correct' and b=='correct' for a,b in diffs),
                               lost=sum(a=='correct' and b!='correct' for a,b in diffs)))
    return dict(coverage=coverage,paired=paired,timing=processing,errors=errors)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('name')
    a = p.parse_args()
    dest,src = ROOT/a.name,ROOT/a.source
    if not a.source.isidentifier() or not a.name.isidentifier() or dest.exists():
        p.error('provide local names and a fresh output')
    report = audit(recordings(src))
    dest.mkdir()
    for name,items in report.items():
        if items:
            table(dest/(name+'.csv'),items)
    write_once(dest/'receipt.json',dict(source=digest(src/'complete.json'),
               tables={f.name:digest(f) for f in dest.glob('*.csv')}))
    for row in report['paired']:
        if row['actor']==row['coat']=='all':
            print(*(row[k] for k in ('mode','role','projected','correct','wrong','paired','paired_deg95')))
