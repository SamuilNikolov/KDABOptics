"""Audit scheduled exposures and compare matched loss patterns and sensors."""
import argparse
from itertools import product
import math

import numpy as np

from .decision_timeline import rows
from .material_trials import setup,verify
from .paced_replay import lost,summary
from .recordings import MODELS,Recording,read
from .score import table
from .sensor_delta import camera,validate_clock
from .weather_data import ROOT


def exposure(row,i,t,actor,pattern):
    """Check event fields before converting CSV strings back into measured values."""
    status = row['status']
    if int(row['frame'])!=i or float(row['scene_s'])!=t:
        raise ValueError('mismatched frame or scene clock')
    if status not in ('injected','stale','processed') or (status=='injected')!=lost(i,pattern):
        raise ValueError('unexpected loss pattern')
    item = dict(frame=i,scene_s=t,status=status,decision=row['decision'],prediction=row.get('prediction',''))
    def number(key):
        value = float(row[key])
        if not math.isfinite(value) or value<0:
            raise ValueError(f'invalid {key}')
        return value
    grabbed = number('queue_ms')+number('grab_ms')
    if status!='processed':
        if (item['decision']!='dropped' or any(row.get(k) for k in
                ('track','prediction','angle_deg','late','compute_ms','retrieve_ms','age_ms'))):
            raise ValueError('dropped frame has output')
        if status=='stale' and (grabbed<1000/30-1e-5 or i==539):
            raise ValueError('invalid stale frame')
        return item
    age = number('age_ms')
    compute = number('compute_ms')
    if abs(age-grabbed-number('retrieve_ms')-compute)>1e-5:
        raise ValueError('age disagrees with component times')
    if (row['late'] not in ('True','False') or
            (abs(age-1000/30)>1e-5 and (row['late']=='True')!=(age>1000/30))):
        raise ValueError('incorrect deadline accounting')
    item.update(age_ms=age,compute_ms=compute,late=row['late']=='True')
    label = item['prediction']
    outcome = 'missed'
    if row.get('track'):
        item['track'] = int(row['track'])
        item['angle_deg'] = number('angle_deg')
        if item['angle_deg']>180 or (label and label not in MODELS):
            raise ValueError('invalid observation')
        outcome = 'abstained' if not label else 'correct' if label==actor else 'wrong'
    elif label or row.get('angle_deg'):
        raise ValueError('missing track')
    if outcome!=item['decision']:
        raise ValueError('decision disagrees with accepted label')
    return item


def load_run(folder,reference,capture_rows=None):
    params = read(folder/'params.json')
    keys = list(product(*(params[k] for k in ('actors','phases','coats','patterns'))))
    if not keys or len(set(keys))!=len(keys) or 'steady' not in params['patterns']:
        raise ValueError('expected unique trials with a steady baseline')
    saved = list(rows(folder,'summary.csv'))
    index = {tuple(r[k] for k in ('actor','phase','coat','pattern')):r for r in saved}
    if set(index)!=set(keys) or len(saved)!=len(keys):
        raise ValueError('incomplete or duplicated clip summary')
    trials = {}
    captures = {}
    for key in keys:
        actor,phase,coat,pattern = key
        clip = key[:3]
        if clip not in captures:
            rec = Recording(verify(setup(actor,phase,coat,1,True,params['edge'])))
            validate_clock(rec.scene,rec.serials)
            base = reference.setdefault(clip,rec)
            if (rec.fps!=30 or rec.lenses[0].w!=params['edge'] or not np.array_equal(rec.scene,base.scene)
                    or not np.allclose(camera(rec),camera(base),atol=1e-6,rtol=0)):
                raise ValueError('different lens, clock or film format')
            captures[clip] = rec
            if capture_rows is not None:
                stats = read(rec.path/'trial.json')['stats']
                capture_rows.append(dict(run=folder.name,actor=actor,phase=phase,coat=coat,
                                         edge=params['edge'],first_eye_only=stats.get('first_eye_only',False),
                                         delivery_fps=stats['delivery_fps'],age_p95_ms=stats['p95_age_ms'],
                                         readback_p50_ms=stats['p50_readback_ms'],skipped=stats['skipped'],
                                         gpu_skips=stats['gpu_skips']))
        scene = captures[clip].scene
        raw = list(rows(folder,'_'.join(key)+'.csv'))
        if len(raw)!=len(scene):
            raise ValueError('expected all scheduled exposures')
        samples = [exposure(r,i,scene[i],actor,pattern) for i,r in enumerate(raw)]
        for metric,value in summary(samples).items():
            if index[key][metric]!=('' if value is None else str(value)):
                raise ValueError(f'{key} disagrees with summary for {metric}')
        trials[key] = samples
    return params,trials


def compare(base,samples):
    """Separate loss from history effects by comparing decisions on shared deliveries."""
    if len(base)!=len(samples) or any((x['frame'],x['scene_s'])!=(y['frame'],y['scene_s'])
                                      for x,y in zip(base,samples)):
        raise ValueError('unpaired exposures')
    stats = summary(samples)
    common = [(x,y) for x,y in zip(base,samples) if x['status']==y['status']=='processed']
    located = [(x,y) for x,y in common if 'angle_deg' in x and 'angle_deg' in y]
    def p95(j):
        if located:
            return round(float(np.percentile([pair[j]['angle_deg'] for pair in located],95)),6)
    stats.update(on_time_per_slot=round(stats['on_time_correct']/stats['slots'],6),
                 on_time_per_processed=round(stats['on_time_correct']/stats['processed'],6),
                 common=len(common),common_located=len(located),
                 base_deg95=p95(0),paired_deg95=p95(1),
                 label_changes=sum(x['prediction']!=y['prediction'] for x,y in common),
                 gained_correct=sum(x['decision']!='correct' and y['decision']=='correct' for x,y in common),
                 lost_correct=sum(x['decision']=='correct' and y['decision']!='correct' for x,y in common),
                 dropped_correct=sum(x['decision']=='correct' and y['decision']=='dropped'
                                     for x,y in zip(base,samples)))
    return stats


def report(runs):
    first = next(iter(runs))
    reference,baseline = runs[first]
    pooled,clips = [],[]
    for name,(params,trials) in runs.items():
        if params['hashes']!=reference['hashes'] or set(trials)!=set(baseline):
            raise ValueError('model or trial sets differ')
        for pattern in params['patterns']:
            pairs = [(name,'steady',trials)]
            if name!=first:
                pairs.append((first,pattern,baseline))
            for base,control,source in pairs:
                meta = dict(run=name,edge=params['edge'],backend=params['backend'],threads=params['threads'],
                            bridge_gaps=params.get('bridge_gaps',False),
                            retry_gap=params.get('retry_gap',False),
                            sustain=params.get('sustain',False),
                            pattern=pattern,baseline=base,control=control)
                if 'motion_scale' in params:
                    meta['motion_scale'] = params['motion_scale']
                left,right = [],[]
                for key in sorted(trials):
                    if key[3]!=pattern:
                        continue
                    a,b = source[key[:3]+(control,)],trials[key]
                    clips.append(dict(meta,actor=key[0],phase=key[1],coat=key[2],**compare(a,b)))
                    left.extend(a)
                    right.extend(b)
                pooled.append(dict(meta,clips=len(left)//540,**compare(left,right)))
    return pooled,clips


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+',help='first run is the cross-run reference')
    a = p.parse_args()
    if not all(n.isidentifier() for n in [a.name,*a.runs]) or len(set(a.runs))!=len(a.runs):
        p.error('use unique local run names')
    reference = {}
    capture_rows = []
    pooled,clips = report({n:load_run(ROOT/n,reference,capture_rows) for n in a.runs})
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'summary.csv',pooled)
    table(folder/'clips.csv',clips)
    table(folder/'capture.csv',capture_rows)
    for r in pooled:
        print(r['run'],r['pattern'],'vs',r['baseline'],r['control'],r['on_time_correct'],
              'of',r['slots'],'age p95',r['age_ms95'],'wrong',r['wrong'])


if __name__=='__main__':
    main()
