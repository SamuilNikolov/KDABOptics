"""Compare post-tracking publication filters on saved Full HD observations."""
import argparse
from collections import Counter,defaultdict

import numpy as np

from .decision_timeline import timeline
from .material_trials import COATS
from .paint_fleet import trials
from .paint_pairs import metrics
from .release import POLICIES,ReleaseGuard
from .score import table
from .weather_data import ROOT


def screen(frames):
    guards = {k:ReleaseGuard(k) for k in POLICIES}
    for f in frames:
        obs = f['observations']
        outputs = {'baseline':obs}
        for policy,guard in guards.items():
            filtered = [dict(o) for o in obs]
            guard.step(filtered,f['t'])
            outputs[policy] = filtered
        yield {key:{o['track']:o['visual_model'] or '' for o in values}
               for key,values in outputs.items()}


def score(trial):
    actor,phase,coat = trial['key']
    params = trial['settings'][0]
    if not (params['startup_margin'] and params['pair'] and params['history']>=3.5):
        raise ValueError('unsupported silhouette replay')
    answers = list(screen(trial['frames']))
    matched = {r['frame']:r['track'] for r in trial['links'] if r['match']=='target'}
    for policy in ('baseline',*POLICIES):
        events = [(i,f['t'],answers[i][policy].get(matched.get(i),''))
                  for i,f in enumerate(trial['frames'])]
        if policy=='baseline':
            if any((i in matched)!=(r['found']=='True') or label!=r['prediction']
                   for (i,_,label),r in zip(events,trial['ticks'],strict=True)):
                raise ValueError('different target association')
        other = Counter()
        for r in trial['links']:
            if r['match']=='target':
                continue
            value = answers[r['frame']][policy][r['track']]
            if value:
                if r['match']=='secondary':
                    other['secondary_correct' if value==r['reference'] else 'secondary_wrong'] += 1
                else:
                    other['unmatched_calls'] += 1
        stats = timeline(events,actor)
        yield dict(run=trial['folder'].name,actor=actor,phase=phase,coat=coat,policy=policy,
                   missed=len(events)-len(matched),abstained=stats['unanswered']-len(events)+len(matched),
                   **{k:other[k] for k in ('secondary_correct','secondary_wrong','unmatched_calls')},
                   **stats),events


def study(folders):
    clips,totals,groups = [],[],[]
    labels = defaultdict(dict)
    for trial in trials(folders):
        for row,events in score(trial):
            if row['policy']=='baseline':
                baseline = row
            row['lost_correct'] = baseline['correct']-row['correct']
            row['removed_wrong'] = baseline['wrong']-row['wrong']
            if row['lost_correct']<0 or row['removed_wrong']<0:
                raise ValueError('filter changed a label')
            if row['first_sustained_ms'] is not None:
                row['delay_ms'] = round(row['first_sustained_ms']-baseline['first_sustained_ms'],3)
            else:
                row['delay_ms'] = None
            clips.append(row)
            labels[row['actor'],row['phase'],row['policy']][row['coat']] = events
    for (actor,phase,policy),series in sorted(labels.items()):
        clocks = [[(i,t) for i,t,_ in series[k]] for k in COATS]
        if any(c!=clocks[0] for c in clocks):
            raise ValueError('finish clocks differ')
        matrix = np.array([[label for _,_,label in series[k]] for k in COATS])
        groups.append(dict(actor=actor,phase=phase,policy=policy,**metrics(matrix,actor)))
    for policy in ('baseline',*POLICIES):
        subset = [r for r in clips if r['policy']==policy]
        values = {key:sum(r[key] for r in subset) for key in
                  ('visible','correct','wrong','missed','abstained','lost_correct','removed_wrong',
                   'secondary_correct','secondary_wrong','unmatched_calls')}
        delays = [r['delay_ms'] for r in subset if r['delay_ms'] is not None]
        totals.append(dict(policy=policy,**values,clips=len(subset),sustained=len(delays),
                           delayed=sum(v>0 for v in delays),max_delay_ms=max(delays,default=None),
                           all_correct=sum(r['all_correct'] for r in groups if r['policy']==policy)))
    return totals,groups,clips


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a = p.parse_args()
    out = ROOT/a.name
    if out.exists() or not all(v.isidentifier() for v in [a.name,*a.runs]):
        p.error('choose local replays and a fresh destination')
    totals,groups,clips = study([ROOT/k for k in a.runs])
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',[dict(runs='+'.join(a.runs),**r) for r in totals])
    table(out/'paint.csv',groups)
    table(out/'clips.csv',clips)
    for r in totals:
        print(r['policy'],r['correct'],r['wrong'],r['delayed'],r['max_delay_ms'])


if __name__=='__main__':
    main()
