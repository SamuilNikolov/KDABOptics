"""Revisit the fixed DA62 landing failure interval on the same development exposures."""
import argparse
from collections import Counter
import csv

import numpy as np

from .broad_audit import verify
from .development_pair import bind
from .geometry import unit
from .recordings import STORE,Recording,evaluation_labels
from .reserve_audit import checked_records
from .reserve_run import verified
from .score import table
from .seed_stability import completed,read_clips,OUTCOMES,FAMILIES
from .view_bench import readout
from .weather_data import ROOT
from .weather_fleet import verify_clock


WINDOWS = {'before':range(166,188),'failure':range(188,210),'after':range(210,232)}


def summarize(name,seed,samples):
    for window,indices in WINDOWS.items():
        if not set(indices)<=samples.keys():
            raise ValueError('incomplete window')
        rows = [samples[i] for i in indices]
        counts = Counter(state for state,label,e in rows)
        errors = [e for state,label,e in rows if state!='missed']
        if (counts.keys()-set(OUTCOMES) or not np.isfinite(errors).all()
                or any((s=='correct')!=(label=='DA62') or bool(label)!=(s in ('wrong','correct'))
                       for s,label,e in rows)):
            raise ValueError('inconsistent observation')
        yield dict(method=name,seed=seed,window=window,first=indices.start,last=indices.stop-1,n=len(rows),
                   **{k:counts[k] for k in OUTCOMES},called_DA42=sum(label=='DA42' for _,label,_ in rows),
                   found_deg95=round(float(np.percentile(errors,95)),6) if errors else None)


def replay(frames,rec,gt):
    """Replicate score.assess nearest-target association for the two saved release arms."""
    verify_clock(rec.scene,frames)
    result = {}
    for f in frames:
        i = f['frame']
        if not gt['visible'][i]:
            continue
        observations = f['observations']
        d = [np.linalg.norm(o['center_px']-gt['center'][i])/gt['size'][i,0] for o in observations]
        if not d or min(d)>=.25:
            result[i] = ('missed',None,np.nan)
            continue
        o = observations[int(np.argmin(d))]
        label = o['visual_model']
        ray = np.asarray(o['ray_enu'],float)
        if o['model']!=label or ray.shape!=(3,) or not np.isclose(np.linalg.norm(ray),1.,rtol=1e-6):
            raise ValueError('unexpected model or bearing')
        actual = unit(gt['state'][i,:3]-rec.lenses[0].eye)
        angle = float(np.degrees(np.arccos(np.clip(actual@ray,-1,1))))
        status = 'correct' if label=='DA62' else 'wrong' if label else 'abstained'
        result[i] = status,label,angle
    return result


def history(folder,clip,expected,indices):
    samples = {}
    with (folder/'frames.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            if r['clip']!=clip.replace('/','_'):
                continue
            i = int(r['frame'])
            state,error = readout(r,'DA62')
            if i in samples:
                raise ValueError('duplicate film frame')
            samples[i] = state,r['prediction'] or None,error
    counts = Counter(s for s,_,_ in samples.values())
    if (list(samples)!=indices or clip!=expected['clip'] or len(samples)!=expected['visible']
            or any(counts[k]!=expected[k] for k in OUTCOMES)):
        raise ValueError('unmatched replay or inconsistent summary')
    return samples


def study(folder,seeds):
    if not seeds or len(set(seeds))!=len(seeds):
        raise ValueError('use distinct completed seeds')
    _,index = bind(folder)
    records = checked_records(folder,index)
    clip, = [k for k,r in index['clips'].items() if r['actor']=='DA62' and r['phase']=='landing']
    rec = Recording(STORE/clip)
    gt = evaluation_labels(rec)
    if gt['model']!='DA62':
        raise ValueError('unexpected aircraft')
    indices = np.flatnonzero(np.r_[True,np.diff(rec.scene)>0] & gt['visible']).tolist()
    rows = []
    runs = completed(ROOT,FAMILIES)
    for seed in seeds:
        verify(seed)
        for family in (*FAMILIES,'Broad'):
            path = ROOT/f'LiveRate{family}{seed}'
            trials = read_clips(path) if family=='Broad' else runs[family][seed]
            data = history(path,clip,trials['DA62','landing'],indices)
            rows.extend(summarize(family,seed,data))
    for arm,name in [('baseline','rank'),('analyzer','guarded')]:
        file,key,digest = records[clip,arm]
        frames,check = verified(file,key)
        data = replay(frames,rec,gt)
        if check!=digest or list(data)!=indices:
            raise ValueError('different paired recording')
        rows.extend(summarize(name,811,data))
    return rows


def cohorts(rows,seeds):
    """Separate the seeds that revealed the failure from later retrainings on the same film."""
    if len(set(seeds))!=len(seeds) or not seeds:
        raise ValueError('expected distinct training seeds')
    families = (*FAMILIES,'Broad')
    index = {}
    for r in rows:
        if r['method'] in ('rank','guarded'):
            continue
        key = r['method'],r['seed'],r['window']
        if (key in index or key[0] not in families or key[1] not in seeds or key[2] not in WINDOWS
                or r['n']!=len(WINDOWS[key[2]]) or sum(r[k] for k in OUTCOMES)!=r['n']
                or not 0<=r['called_DA42']<=r['wrong']):
            raise ValueError('invalid landing comparison')
        index[key] = r
    if len(index)!=len(families)*len(seeds)*len(WINDOWS):
        raise ValueError('incomplete landing comparison')
    for label,subset in [('initial',[s for s in seeds if s in (811,812,813)]),
                         ('additional',[s for s in seeds if s not in (811,812,813)])]:
        if not subset:
            continue
        for family in families:
            for window in WINDOWS:
                batch = [index[family,s,window] for s in subset]
                yield dict(group=label,seeds=' '.join(map(str,subset)),method=family,window=window,
                           all_DA42_runs=sum(r['called_DA42']==r['n'] for r in batch),
                           **{k:sum(r[k] for r in batch) for k in ('n',*OUTCOMES,'called_DA42')})


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('name')
    p.add_argument('seeds',type=int,nargs='+')
    a = p.parse_args()
    dest = ROOT/a.name
    if not a.source.isidentifier() or not a.name.isidentifier() or dest.exists():
        p.error('provide a local comparison and new output name')
    rows = study(ROOT/a.source,a.seeds)
    grouped = list(cohorts(rows,a.seeds))
    dest.mkdir()
    table(dest/'windows.csv',rows)
    table(dest/'cohorts.csv',grouped)
    for r in rows:
        if r['window']=='failure':
            print(*(r[k] for k in ('method','seed','correct','wrong','missed','abstained','found_deg95')))
