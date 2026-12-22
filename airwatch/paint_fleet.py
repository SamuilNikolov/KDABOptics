"""Count all projected airframes and unmatched calls in completed Full HD paint replays."""
import argparse
from collections import Counter,defaultdict
from itertools import product

import numpy as np

from .decision_timeline import rows
from .material_trials import AIRFRAMES,COATS,PASSES,setup,verify
from .recordings import MODELS,Recording,read
from .score import table
from .sensor_delta import config,validate_clock
from .track_audit import audit
from .weather_data import ROOT


OTHER = ('duplicate','edge','unexplained')
OUTPUTS = ('visual','prediction')


def tally(actor,projected,links):
    """Count each (frame, reference aircraft) once, including fully missed traffic."""
    known = set(projected)
    if len(known)!=len(projected) or any(k not in MODELS for i,k in known):
        raise ValueError('invalid projected fleet')
    hits,tracks = set(),set()
    totals = Counter()
    per_model = defaultdict(Counter)
    for _,model in projected:
        role = 'target' if model==actor else 'secondary'
        totals[role+'_projected'] += 1
        per_model[model]['projected'] += 1
    for r in links:
        match,ref = r['match'],r['reference']
        track = r['frame'],r['track']
        if track in tracks or track[1] is None:
            raise ValueError('duplicate or missing track')
        tracks.add(track)
        totals['observations'] += 1
        totals[match] += 1
        if ref is not None:
            key = r['frame'],ref
            if key in hits or key not in known or match!=('target' if ref==actor else 'secondary'):
                raise ValueError('inconsistent reference association')
            hits.add(key)
            per_model[ref]['localized'] += 1
        elif match not in OTHER:
            raise ValueError('invalid unmatched observation')
        for key in OUTPUTS:
            label = r[key]
            if label is None:
                continue
            if label not in MODELS:
                raise ValueError('unknown type')
            totals[match+'_'+key+'_calls'] += 1
            if ref is not None:
                outcome = key+('_correct' if label==ref else '_wrong')
                totals[match+'_'+outcome] += 1
                per_model[ref][outcome] += 1
        totals['output_disagreements'] += r['visual']!=r['prediction']
    values = dict(observations=totals['observations'],output_disagreements=totals['output_disagreements'])
    for role in ('target','secondary',*OTHER):
        values[role] = totals[role]
        if role in ('target','secondary'):
            values[role+'_projected'] = totals[role+'_projected']
            values[role+'_missed'] = totals[role+'_projected']-totals[role]
        for key in OUTPUTS:
            prefix = role+'_'+key
            values[prefix+'_calls'] = totals[prefix+'_calls']
            if role in ('target','secondary'):
                for suffix in ('_correct','_wrong'):
                    values[prefix+suffix] = totals[prefix+suffix]
                values[prefix+'_abstained'] = totals[role]-totals[prefix+'_calls']
    by_model = []
    for ref,c in sorted(per_model.items()):
        stats = dict(reference=ref,role='target' if ref==actor else 'secondary',
                     projected=c['projected'],localized=c['localized'],missed=c['projected']-c['localized'])
        for key in OUTPUTS:
            for suffix in ('_correct','_wrong'):
                stats[key+suffix] = c[key+suffix]
            stats[key+'_abstained'] = c['localized']-c[key+'_correct']-c[key+'_wrong']
        by_model.append(stats)
    return values,by_model


def verify_ticks(rec,frames,ticks,take):
    validate_clock(rec.scene,rec.serials)
    if rec.fps!=30 or (rec.lenses[0].w,rec.lenses[0].h)!=(1920,1080):
        raise ValueError('expected Full HD at 30 Hz')
    for i,(t,f,s) in enumerate(zip(rec.scene,frames,ticks,strict=True)):
        if (i!=f['frame'] or i!=int(s['frame']) or take!=int(s['take']) or
                not np.isfinite(f['t']) or abs(f['t']-t)>1.1e-8 or
                f['t']!=float(s['tick']) or t!=float(s['scene_s'])):
            raise ValueError('frame or timestamp mismatch')


def width_counts(actor,projected,links):
    """Use reference width even for misses. Each row represents a model and width band."""
    localized = {(r['frame'],r['reference']):r['visual'] for r in links if r['reference'] is not None}
    grouped = defaultdict(Counter)
    for key,w in projected.items():
        if not np.isfinite(w) or w<=0:
            raise ValueError('invalid projected width')
        _,model = key
        band = int(np.searchsorted([30,60,90,150],w,side='right'))
        counts = grouped[model,band]
        counts['projected'] += 1
        label = localized.get(key)
        status = ('missed' if key not in localized else 'abstained' if label is None else
                  'correct' if label==model else 'wrong')
        counts[status] += 1
    for (model,band),c in sorted(grouped.items()):
        yield dict(role='target' if model==actor else 'secondary',reference=model,
                   min_width_px=(0,30,60,90,150)[band],max_exclusive_px=(30,60,90,150,None)[band],
                   projected=c['projected'],missed=c['missed'],abstained=c['abstained'],
                   correct=c['correct'],wrong=c['wrong'])


def trials(folders):
    """Yield one verified clip at a time, including all geometric reference associations."""
    expected = set(product(AIRFRAMES,PASSES,COATS))
    signature = None
    seen = set()
    for folder in folders:
        ticks = defaultdict(list)
        for s in rows(folder,'ticks.csv'):
            ticks[s['actor'],s['phase'],s['coat']].append(s)
        params = read(folder/'params.json')
        if set(ticks)!=set(product(params['actors'],params['phases'],COATS)):
            raise ValueError('missing or unexpected clips')
        for key in sorted(ticks):
            if key not in expected or key in seen:
                raise ValueError('invalid or repeated clip')
            seen.add(key)
            a,p,c = key
            settings = config(folder,a,p)
            if settings[1]!=1920 or (signature is not None and signature!=settings):
                raise ValueError('changed sensor or replay configuration')
            signature = settings
            path = verify(setup(a,p,c,params['take'],True,1920))
            frames = read(folder/('_'.join(key)+'.json'))
            rec = Recording(path)
            verify_ticks(rec,frames,ticks[key],params['take'])
            projected = {}
            recorded,links = audit(path,frames,projected=projected)
            counts,by_model = tally(a,projected,links)
            if counts['target_projected']!=540 or any(counts[k]!=recorded[k] for k in
                    ('target','secondary','observations',*OTHER)):
                raise ValueError('inconsistent fleet counts')
            yield dict(folder=folder,key=key,settings=settings,rec=rec,ticks=ticks[key],
                       frames=frames,projected=projected,links=links,counts=counts,by_model=by_model,
                       identity_changes=recorded['identity_changes'])
    if seen!=expected:
        raise ValueError('expected all twenty Full HD paint trials')


def report(folders):
    clips,details,errors,widths = [],[],[],[]
    for trial in trials(folders):
        a,p,c = trial['key']
        meta = dict(run=trial['folder'].name,actor=a,phase=p,coat=c)
        clips.append(dict(**meta,identity_changes=trial['identity_changes'],**trial['counts']))
        details.extend(dict(**meta,**r) for r in trial['by_model'])
        widths.extend(dict(**meta,**r) for r in width_counts(a,trial['projected'],trial['links']))
        for r in trial['links']:
            if any(r[k] and r[k]!=r['reference'] for k in OUTPUTS):
                errors.append(dict(**meta,**r))
    total = {k:sum(row[k] for row in clips) for k in clips[0] if k not in ('run','actor','phase','coat')}
    return total,clips,details,errors,widths


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a = p.parse_args()
    out = ROOT/a.name
    if out.exists() or not all(v.isidentifier() for v in [a.name,*a.runs]):
        p.error('use local run identifiers and a fresh destination')
    total,clips,details,errors,widths = report([ROOT/k for k in a.runs])
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',[dict(runs='+'.join(a.runs),**total)])
    table(out/'clips.csv',clips)
    table(out/'models.csv',details)
    table(out/'widths.csv',widths)
    if errors:
        table(out/'review.csv',errors)
    print(total)


if __name__=='__main__':
    main()
