"""Compare Full HD paint replays when detections and track IDs can differ."""
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import product
import json

import numpy as np

from .decision_timeline import timeline
from .material_trials import AIRFRAMES,COATS,PASSES
from .motion_delta import geometry
from .paint_fleet import trials,OTHER
from .paint_pairs import metrics
from .recordings import evaluation_labels
from .score import table
from .secondary_delta import summarize
from .sensor_delta import measure,angle_stats
from .sensor_transfer import timing
from .weather_data import ROOT


CHANGES = {'sweep':('sweep','rank','slow'),'sustain':('sustain',False,True),
           'search':('sweep','rank','slow_search'),'outline':('sweep','slow','slow_search')}


def validate(base,variant,change):
    if change not in CHANGES:
        raise ValueError('unsupported change')
    field,original,changed = CHANGES[change]
    values = []
    for settings,want in zip((base,variant),(original,changed)):
        config,edge,norm,reference = settings
        cfg = dict(config)
        if (edge!=1920 or norm or reference or cfg.pop(field)!=want):
            raise ValueError('expected two native Full HD replays and the specified treatment')
        values.append(cfg)
    if values[0]!=values[1]:
        raise ValueError('other configuration differences')


def outcomes(projected,links):
    result = dict.fromkeys(projected,'miss')
    for r in links:
        ref = r['reference']
        if ref is None:
            continue
        key = r['frame'],ref
        if key not in result or result[key]!='miss':
            raise ValueError('unexpected or duplicate association')
        label = r['visual']
        result[key] = 'correct' if label==ref else 'abstain' if label is None else 'wrong'
    return result


def track_digest(frames):
    """Include all saved tracks, even those without a matched aircraft."""
    h = sha256()
    for record in geometry(frames):
        h.update(json.dumps(record,allow_nan=False,separators=(',',':')).encode('utf8'))
        h.update(b'\n')
    return h.hexdigest()


def collect(folders):
    runs = {}
    times = {f:timing(f) for f in folders}
    for trial in trials(folders):
        key,rec = trial['key'],trial['rec']
        actor = key[0]
        angles,labels = measure(rec,trial['frames'],trial['ticks'],evaluation_labels(rec))
        states = outcomes(trial['projected'],trial['links'])
        for i,t,label in labels:
            state = ('correct' if label==actor else 'wrong' if label else
                     'abstain' if np.isfinite(angles[i]) else 'miss')
            if states[i,actor]!=state:
                raise ValueError('primary and fleet associations disagree')
        runs[key] = dict(clock=[t for _,t,_ in labels],angles=angles,labels=[s for _,_,s in labels],
                         timing=times[trial['folder']][key],timeline=timeline(labels,actor),
                         states=states,settings=trial['settings'],projected=trial['projected'],
                         digest=track_digest(trial['frames']),
                         extras={k:trial['counts'][k+'_visual_calls'] for k in OTHER},
                         identity_changes=trial['identity_changes'])
    return runs


def transitions(pairs):
    # Remove joint misses only for the existing union-localized helper.
    both = pairs['miss','miss']
    data = summarize(Counter({k:v for k,v in pairs.items() if k!=('miss','miss')}))
    return dict(projected=sum(pairs.values()),both_missed=both,
                baseline_missed=both+data['new_localized'],variant_missed=both+data['lost_localized'],**data)


def rays(left,right):
    before,after = angle_stats([left,right])
    return dict(paired=before['paired'],baseline_deg95=before['paired_deg95'],
                variant_deg95=after['paired_deg95'])


def compare(left,right,change):
    if set(left)!=set(right) or set(left)!=set(product(AIRFRAMES,PASSES,COATS)):
        raise ValueError('need all twenty paired clips')
    totals = dict(target=Counter(),secondary=Counter())
    clips,groups = [],[]
    angles = [[],[]]
    extras = Counter()
    for key in sorted(left):
        actor,phase,coat = key
        a,b = left[key],right[key]
        validate(a['settings'],b['settings'],change)
        if change=='outline' and a['digest']!=b['digest']:
            raise ValueError('changed tracking geometry in silhouette comparison')
        if (a['clock']!=b['clock'] or a['projected']!=b['projected'] or
                any(r['states'].keys()!=r['projected'].keys() for r in (a,b))):
            raise ValueError('different exposure clock or reference coverage')
        pairs = dict(target=Counter(),secondary=Counter())
        for item,state in a['states'].items():
            role = 'target' if item[1]==actor else 'secondary'
            pairs[role][state,b['states'][item]] += 1
        for role,bins in pairs.items():
            totals[role].update(bins)
            row = dict(actor=actor,phase=phase,coat=coat,role=role,**transitions(bins))
            if role=='target':
                row.update(rays(a['angles'],b['angles']))
                for i,(side,run) in enumerate([('baseline',a),('variant',b)]):
                    angles[i].extend(run['angles'])
                    row.update({side+'_'+k:v for k,v in run['timing'].items()})
                    for field in ('first_sustained_ms','longest_unanswered_frames','longest_wrong_frames','switches'):
                        row[side+'_'+field] = run['timeline'][field]
            clips.append(row)
        for side,run in [('baseline',a),('variant',b)]:
            for reason,n in run['extras'].items():
                extras[side+'_'+reason+'_calls'] += n
            extras[side+'_identity_changes'] += run['identity_changes']
    for actor,phase in product(AIRFRAMES,PASSES):
        group = dict(actor=actor,phase=phase)
        for side,records in [('baseline',left),('variant',right)]:
            batch = [records[actor,phase,c] for c in COATS]
            if any(r['clock']!=batch[0]['clock'] for r in batch):
                raise ValueError('different paint exposure clocks')
            scores = metrics(np.asarray([r['labels'] for r in batch]),actor)
            group.update({side+'_'+k:v for k,v in scores.items()})
        groups.append(group)
    summary = [dict(role=k,**transitions(v)) for k,v in totals.items()]
    summary[0].update(rays(*angles))
    return summary,clips,groups,dict(extras)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--change',choices=tuple(CHANGES),default='sweep')
    p.add_argument('--base',nargs='+',required=True)
    p.add_argument('--variant',nargs='+',required=True)
    a = p.parse_args()
    out = ROOT/a.name
    if out.exists() or not all(s.isidentifier() for s in [a.name,*a.base,*a.variant]):
        p.error('use local runs and a new output name')
    data = [collect([ROOT/k for k in runs]) for runs in (a.base,a.variant)]
    summary,clips,groups,extras = compare(*data,a.change)
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',[dict(base='+'.join(a.base),variant='+'.join(a.variant),**r) for r in summary])
    table(out/'clips.csv',clips)
    table(out/'paint.csv',groups)
    table(out/'unmatched.csv',[extras])
    for r in summary:
        print(r['role'],r['projected'],r['baseline_correct'],r['variant_correct'],r['new_correct'],r['lost_correct'])


if __name__=='__main__':
    main()
