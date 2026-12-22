"""Screen causal track-start policies on saved Diamond observations, before scoring."""
import argparse
from collections import defaultdict
import math

from .decision_timeline import rows,timeline
from .material_trials import AIRFRAMES,COATS,PASSES,setup,verify
from .recordings import MODELS,Recording,evaluation_labels,read
from .recheck import early_margin
from .score import table
from .sensor_delta import measure,validate_clock
from .weather_data import ROOT

RULES = ('baseline','hold','ramp','ramp_short')


def screen(frames):
    """Use only track IDs, time and visual scores. Never upgrade an abstention."""
    starts = {}
    previous = -math.inf
    for frame in frames:
        t = frame['t']
        if not math.isfinite(t) or t<=previous:
            raise ValueError('invalid time')
        previous = t
        tracks = {}
        for o in frame['observations']:
            ident = o['track']
            if ident is None or ident in tracks:
                raise ValueError('missing or duplicate track')
            age = t-starts.setdefault(ident,t)
            label = o['visual_model'] or ''
            output = dict.fromkeys(RULES,label)
            if label:
                scores = o['model_scores']
                if (set(scores)!=set(MODELS) or not all(math.isfinite(v) for v in scores.values())
                        or label!=max(scores,key=scores.get)):
                    raise ValueError('invalid visual probabilities')
                if age<1.5-1.e-8:
                    output['hold'] = ''
                for rule,seconds in [('ramp',1.5),('ramp_short',.75)]:
                    if not early_margin(scores,age,seconds):
                        output[rule] = ''
            tracks[ident] = output
        yield tracks


def verify_replay(original,replayed,outcomes):
    count = 0
    for src,dst,expected in zip(original,replayed,outcomes,strict=True):
        if src['t']!=dst['t'] or src['frame']!=dst['frame']:
            raise ValueError('different frame clock')
        for a,b in zip(src['observations'],dst['observations'],strict=True):
            if any(a[key]!=b[key] for key in ('track','center_px','width_px','ray_enu','model_scores')):
                raise ValueError('visual evidence changed')
            label = expected[a['track']]['ramp']
            if (b['visual_model'] or '')!=label:
                raise ValueError('replay decision differs from screen')
            withheld = bool(a['visual_model'] and not label)
            if b['startup_withheld']!=withheld or (withheld and (b['metric'] or b['attitude'] or b['model'])):
                raise ValueError('inconsistent decision metadata')
            count += 1
    return count


def study(folder,verify_folder=None,*,trials=None):
    p = read(folder/'params.json')
    if p.get('startup_margin') or not (p['stepped'] and p['save'] and p['clock']=='grid' and p['hz']==30):
        raise ValueError('expected a saved 30 Hz stepped run')
    clips = defaultdict(list)
    for r in rows(folder,'ticks.csv'):
        if int(r['take'])!=p['take']:
            raise ValueError('inconsistent take')
        clips[r['actor'],r['phase'],r['coat']].append(r)
    if set(clips)!={(a,b,c) for a in p['actors'] for b in p['phases'] for c in COATS}:
        raise ValueError('incomplete recordings')
    for (actor,phase,coat),ticks in sorted(clips.items()):
        if actor not in AIRFRAMES or phase not in PASSES:
            raise ValueError('unexpected aircraft')
        frames = read(folder/f'{actor}_{phase}_{coat}.json')
        outcomes = list(screen(frames))
        if verify_folder:
            saved = read(verify_folder/f'{actor}_{phase}_{coat}.json')
            n = verify_replay(frames,saved,outcomes)
            print(actor,phase,coat,n,'observations verified',flush=True)
        rec = Recording(verify(setup(actor,phase,coat,p['take'],True,p.get('edge',1280))))
        validate_clock(rec.scene,rec.serials)
        # Match the original evaluator only after all policies have made decisions.
        tracks = []
        _,base = measure(rec,frames,ticks,evaluation_labels(rec),matched_tracks=tracks)
        baseline = timeline(base,actor)
        for rule in RULES:
            samples = [(i,t,outcomes[i][track][rule] if track is not None else '')
                       for (i,t,_),track in zip(base,tracks)]
            if trials is not None:
                key = actor,phase,rule,coat
                if key in trials:
                    raise ValueError('duplicate recording')
                trials[key] = [(t,track,label) for (_,t,label),track in zip(samples,tracks)]
            stats = timeline(samples,actor)
            if rule=='baseline' and samples!=base:
                raise ValueError('baseline mismatch')
            yield dict(run=folder.name,actor=actor,phase=phase,coat=coat,rule=rule,
                       lost_correct=baseline['correct']-stats['correct'],
                       suppressed_wrong=baseline['wrong']-stats['wrong'],
                       missed=tracks.count(None),abstained=stats['unanswered']-tracks.count(None),**stats)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output')
    p.add_argument('runs',nargs='+')
    p.add_argument('--verify',help='verify every observation against the corresponding startup-margin run')
    a = p.parse_args()
    if not all(s.isidentifier() for s in [a.output,*a.runs]) or len(set(a.runs))!=len(a.runs):
        p.error('use unique local experiment names')
    if a.verify is not None and not a.verify.isidentifier():
        p.error('use a local replay identifier')
    verified = ROOT/a.verify if a.verify else None
    if verified and not read(verified/'params.json').get('startup_margin'):
        p.error('expected --startup-margin on the verification replay')
    results = [row for name in a.runs for row in study(ROOT/name,verified)]
    folder = ROOT/a.output
    folder.mkdir(exist_ok=False)
    table(folder/'clips.csv',results)
    totals = []
    for name in a.runs:
        for rule in RULES:
            data = [r for r in results if r['run']==name and r['rule']==rule]
            counts = {k:sum(r[k] for r in data) for k in ('visible','correct','wrong','missed',
                      'abstained','lost_correct','suppressed_wrong')}
            totals.append(dict(run=name,rule=rule,**counts))
            print(name,rule,counts['correct'],'correct',counts['wrong'],'wrong')
    table(folder/'summary.csv',totals)


if __name__=='__main__':
    main()
