"""Separate a missed aircraft, a weak leading score and an incorrect leader in the detail probes."""
import argparse
from collections import Counter,defaultdict
from itertools import product

import numpy as np

from .detail_loss import CASES,AIRFRAMES,PASSES,COATS,ROOT,plan,digest,identifier,verify,setup,verified
from .recordings import MODELS,read
from .score import table
from .track_audit import reference_scene
from .weather_fleet import measure


def evidence(actor,o):
    if o is None:
        return 'missed',None
    scores = o['model_scores']
    if set(scores)!=set(MODELS) or any(not 0<=s<=1 for s in scores.values()):
        raise ValueError('invalid visual scores')
    label,candidate = o['visual_model'],o['candidate']
    if label!=o['model'] or (label and label!=candidate):
        raise ValueError('unexpected visual override')
    if candidate is None:
        if any(scores.values()):
            raise ValueError('unexpected scores without a leader')
        return 'no_leader',None
    if (candidate not in MODELS or scores[candidate]!=max(scores.values())
            or not np.isclose(sum(scores.values()),1,atol=1.e-5,rtol=0)):
        raise ValueError('inconsistent leader')
    gap = scores[actor]-max(s for k,s in scores.items() if k!=actor)
    if label:
        result = 'correct' if label==actor else 'wrong'
    elif candidate!=actor:
        result = 'wrong_leader'
    elif scores[candidate]<.39:
        result = 'weak_top'
    elif gap<.10:
        result = 'below_10'
    elif gap<.18:
        result = 'below_18'
    else:
        result = 'other_gate'
    return result,gap


def ordered(scene,frames):
    actor = scene[1]
    links = []
    _,outcomes = measure(scene,frames,links_out=links)
    assigned = {r['frame']:r['track'] for r in links if r['reference']==actor}
    items = []
    for frame in frames:
        i = frame['frame']
        obs = next((o for o in frame['observations'] if o['track']==assigned.get(i)),None)
        reason,margin = evidence(actor,obs)
        state = reason if reason in ('wrong','correct') else 'miss' if obs is None else 'abstain'
        if outcomes[i,actor][0]!=state:
            raise ValueError('assignment disagreement')
        items.append((reason,margin,obs))
    return items


BINS = ('missed','correct','wrong','no_leader','wrong_leader','weak_top','below_10','below_18','other_gate')


def median(values):
    return round(float(np.median(values)),5) if values else None


def paired(base,probe):
    counts = Counter()
    gaps,centers,widths = [],[],[]
    for (control,g0,a),(status,g1,b) in zip(base,probe,strict=True):
        if status not in BINS or control not in BINS:
            raise ValueError('unknown outcome')
        counts[status] += 1
        if control=='correct' and status!='correct':
            counts['lost'] += 1
            counts['lost_'+status] += 1
        if control!='correct' and status=='correct':
            counts['gained'] += 1
        if g0 is not None and g1 is not None:
            gaps.append((g0,g1))
            centers.append(np.linalg.norm(np.subtract(a['center_px'],b['center_px'])))
            widths.append(abs(a['width_px']-b['width_px']))
            counts['leader_changed'] += int(a['candidate']!=b['candidate'])
    return dict(frames=len(base),**{k:counts[k] for k in (*BINS,'gained','lost','leader_changed')},
                **{'lost_'+k:counts['lost_'+k] for k in BINS if k!='correct'},
                paired_scores=len(gaps),signed_gap_before=median([a for a,b in gaps]),
                signed_gap_after=median([b for a,b in gaps]),gap_change=median([b-a for a,b in gaps]),
                center_shift_px=median(centers),abs_width_change_px=median(widths))


def evaluate(folder,preview):
    spec = plan()
    token = identifier(spec)
    if spec!=read(folder/'plan.json'):
        raise ValueError('source or model changed')
    if not preview:
        complete = read(folder/'complete.json')
        if (token!=complete['plan'] or len(complete['records'])!=len(CASES)*len(COATS)*4
                or any(digest(folder/k)!=complete['tables'][k] for k in ('summary.csv','timing.csv'))):
            raise ValueError('incomplete detail experiment')
    pooled = defaultdict(lambda:defaultdict(list))
    for actor,phase,coat in product(AIRFRAMES,PASSES,('blue',) if preview else COATS):
        path = verify(setup(actor,phase,coat,stepped=True,edge=1920))
        source = {k:digest(path/k) for k in ('Live.mp4','trial.json','timestamps.csv','film.json')}
        scene = reference_scene(path)
        for case in CASES:
            name = f'{actor}_{phase}_{coat}_{case}.json'
            key = dict(plan=token,source=source,actor=actor,phase=phase,coat=coat,case=case)
            frames,checksum = verified(folder/name,key)
            if not preview and checksum!=complete['records'][name]:
                raise ValueError('changed detail records')
            data = ordered(scene,frames)
            if len(data)!=540:
                raise ValueError('incomplete pass')
            for scope in ((actor,phase,coat),(actor,'both','pooled'),('both','both','pooled')):
                pooled[scope][case].extend(data)
    for (actor,phase,coat),group in sorted(pooled.items()):
        for case in CASES:
            yield dict(actor=actor,phase=phase,coat=coat,case=case,**paired(group['original'],group[case]))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('name')
    p.add_argument('--blue-only',action='store_true',help='interim audit limited to completed blue recordings')
    a = p.parse_args()
    output = ROOT/a.name
    if not a.source.isidentifier() or not a.name.isidentifier() or output.exists():
        p.error('use local names and a new report directory')
    rows = list(evaluate(ROOT/a.source,a.blue_only))
    output.mkdir()
    table(output/('blue.csv' if a.blue_only else 'summary.csv'),rows)
    for row in rows:
        if row['phase']=='both':
            print(*(row[k] for k in ('actor','case','correct','wrong','wrong_leader','gap_change')))
