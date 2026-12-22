"""Screen causal decisions on confirmed tracks with persistent but weak outline margins."""
import argparse
from collections import defaultdict
from math import isfinite

from .decision_timeline import rows
from .material_trials import AIRFRAMES,COATS,PASSES,setup,verify
from .recordings import MODELS,Recording,evaluation_labels,read
from .score import table
from .sensor_delta import measure,validate_clock
from .weather_data import ROOT

WAITS = (1.5,3.,5.)


def screen(frames,scale):
    """Return opportunities only. Ignore aircraft labels and do not revise published estimates."""
    state = {}
    previous = -float('inf')
    for frame in frames:
        now = frame['t']
        if not isfinite(now) or now<=previous:
            raise ValueError('out-of-order observations')
        previous = now
        state = {k:v for k,v in state.items() if now-v[1]<=.15}
        opportunities = {}
        for o in frame['observations']:
            key = o['track']
            if key in opportunities:
                raise ValueError('duplicate track')
            opportunities[key] = None
            name = o['candidate']
            if (not name or o['clutter_check'] or o['width_px']*scale<60):
                state.pop(key,None)
                continue
            scores = o['model_scores']
            if (set(scores)!=set(MODELS) or not all(isfinite(v) for v in scores.values())
                    or scores[name]!=max(scores.values()) or o['visual_model'] not in (None,name)):
                raise ValueError('inconsistent visual estimate')
            first,second = sorted(scores.values(),reverse=True)[:2]
            past = state.get(key)
            if past is None or past[0]!=name:
                past = (name,now,now,0,0)
            _,_,start,hits,strong = past
            if not o.get('rechecked'):
                hits += 1
                strong += int(bool(o['visual_model']) and not o.get('retained'))
            state[key] = name,now,start,hits,strong
            if (not o['visual_model'] and not o.get('rechecked') and hits>=12
                    and not o['startup_withheld'] and first>=.39 and .10<=first-second<.18):
                opportunities[key] = (name,now-start,strong)
        yield opportunities


def changes(proposals,associations):
    """Only scoring sees target identity and the match category."""
    total = defaultdict(int)
    for ident,proposal in proposals.items():
        ref,role = associations[ident]
        if proposal is None:
            continue
        label,age,strong = proposal
        outcome = ('correct' if ref==label else 'wrong') if role in ('target','secondary') else 'call'
        for seconds in WAITS:
            if age+1e-8>=seconds:
                for count in (0,1,5):
                    if strong>=count:
                        total[seconds,count,role+'_'+outcome] += 1
    if proposals.keys()!=associations.keys():
        raise ValueError('unmatched tracks')
    return total


def result(meta,counts):
    for wait in WAITS:
        for minimum in (0,1,5):
            fields = ('target_correct','target_wrong','secondary_correct','secondary_wrong',
                      'unexplained_call','edge_call','duplicate_call','other_call')
            unknown = {k for w,n,k in counts if k not in fields}
            if unknown:
                raise ValueError(f'unrecognized decision categories {unknown}')
            yield dict(meta,seconds=wait,prior=minimum,**{k:counts[wait,minimum,k] for k in fields})


def paint(folder):
    params = read(folder/'params.json')
    if (not params['retain'] or not params['stepped'] or not params['save'] or
            params['hz']!=30 or params['clock']!='grid' or not params['reference_gates']):
        raise ValueError('expected saved stepped retention run')
    edge = params['edge']
    grouped = defaultdict(list)
    for tick in rows(folder,'ticks.csv'):
        grouped[tick['actor'],tick['phase'],tick['coat']].append(tick)
    if set(grouped)!={(a,p,c) for a in params['actors'] for p in params['phases'] for c in COATS}:
        raise ValueError('incomplete paint recordings')
    for (actor,phase,coat),ticks in sorted(grouped.items()):
        if actor not in AIRFRAMES or phase not in PASSES or any(int(r['take'])!=params['take'] for r in ticks):
            raise ValueError('inconsistent stepped trial')
        key = f'{actor}_{phase}_{coat}'
        frames = read(folder/(key+'.json'))
        choices = list(screen(frames,1280/edge))
        rec = Recording(verify(setup(actor,phase,coat,params['take'],True,edge)))
        validate_clock(rec.scene,rec.serials)
        ids = []
        measure(rec,frames,ticks,evaluation_labels(rec),matched_tracks=ids)
        proposals = {(i,k):v for i,r in enumerate(choices) for k,v in r.items()}
        refs = {(i,k):(actor,'target') if ids[i]==k else ('','other') for i,k in proposals}
        yield from result(dict(run=folder.name,clip=key),changes(proposals,refs))


def weather(folder):
    clips = list(rows(folder,'summary.csv'))
    if (not clips or len({r['clip'] for r in clips})!=len(clips)
            or any(r['retain']!='True' or not r['clip'].startswith(('WX_Heavy_','M4_','M6_'))
                   or 'Reserve' in r['clip'] for r in clips)):
        raise ValueError('expected development retention runs')
    refs = defaultdict(dict)
    for r in rows(folder,'associations.csv'):
        key = int(r['frame']),int(r['track'])
        if key in refs[r['clip']]:
            raise ValueError('duplicate association')
        refs[r['clip']][key] = r['reference'],r['match'],r['visual']
    if set(refs)!={r['clip'] for r in clips}:
        raise ValueError('different association set')
    for row in clips:
        clip = row['clip']
        frames = read(folder/(clip.replace('/','_')+'.json'))
        proposals = {}
        for f,choices in zip(frames,screen(frames,1.),strict=True):
            for o in f['observations']:
                key = f['frame'],o['track']
                if key in proposals or (o['visual_model'] or '')!=refs[clip][key][2]:
                    raise ValueError('invalid association')
                proposals[key] = choices[o['track']]
        associations = {k:v[:2] for k,v in refs[clip].items()}
        yield from result(dict(run=folder.name,clip=clip),changes(proposals,associations))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--paint',nargs='+',required=True)
    p.add_argument('--weather',required=True)
    a = p.parse_args()
    if not all(n.isidentifier() for n in [a.name,*a.paint,a.weather]):
        p.error('use local experiment names')
    trials = [r for name in a.paint for r in paint(ROOT/name)]
    trials.extend(weather(ROOT/a.weather))
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'changes.csv',trials)


if __name__=='__main__':
    main()
