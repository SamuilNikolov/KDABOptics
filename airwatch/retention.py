"""Offline screening of lower release thresholds after strong visual confirmation."""
import argparse
from collections import defaultdict
from .recheck import Retention
from .decision_age import screen
from .decision_timeline import rows
from .material_trials import COATS,setup,verify
from .recordings import Recording,evaluation_labels,read
from .sensor_delta import measure,validate_clock
from .score import table
from .weather_data import ROOT


def verify_replay(original,replay,proposals):
    checked = 0
    for a,b,decisions in zip(original,replay,proposals,strict=True):
        if (a['frame'],a['t'])!=(b['frame'],b['t']):
            raise ValueError('different frame times')
        for source,actual in zip(a['observations'],b['observations'],strict=True):
            if any(source[k]!=actual[k] for k in ('track','ray_enu','center_px','width_px','model_scores')):
                raise ValueError('changed source evidence')
            label,candidate,margin = decisions[source['track']]
            retained = margin is not None and margin>=.10
            expected = candidate if retained else label
            if (actual['visual_model'] or '')!=expected or bool(actual.get('retained'))!=retained:
                raise ValueError('retention decision mismatch')
            checked += 1
    return checked


def study(folder,verify_folder=None):
    p = read(folder/'params.json')
    if (not p['stepped'] or not p['save'] or p['hz']!=30 or p['clock']!='grid'
            or p['history']<3.5 or not p['clutter_check'] or p['confirmations'] or p.get('startup_margin')):
        raise ValueError('expected unfiltered long-history 30 Hz stepped visual outputs with clutter check')
    edge = p.get('edge',1280)
    if edge!=1280 and not p.get('reference_gates'):
        raise ValueError('use reference gates on high-resolution runs')
    clips = defaultdict(list)
    for r in rows(folder,'ticks.csv'):
        if int(r['take'])!=p['take']:
            raise ValueError('different paint take')
        clips[r['actor'],r['phase'],r['coat']].append(r)
    if set(clips)!={(a,b,c) for a in p['actors'] for b in p['phases'] for c in COATS}:
        raise ValueError('incomplete set')
    for (actor,phase,coat),ticks in sorted(clips.items()):
        rec = Recording(verify(setup(actor,phase,coat,p['take'],True,edge)))
        validate_clock(rec.scene,rec.serials)
        frames = read(folder/f'{actor}_{phase}_{coat}.json')
        proposals = []
        rule = Retention()
        starts = {}
        for frame,outcomes in zip(frames,screen(frames),strict=True):
            predictions = {}
            for o in frame['observations']:
                i = o['track']
                label = outcomes[i]['ramp']
                margin = rule.step(o,frame['t'],label,1280/edge)
                # The startup rule cannot release scores below the usual margin.
                if frame['t']-starts.setdefault(i,frame['t'])<1.5:
                    margin = None
                predictions[i] = label,o['candidate'],margin
            proposals.append(predictions)
        if verify_folder is not None:
            saved = read(verify_folder/f'{actor}_{phase}_{coat}.json')
            print(actor,phase,coat,verify_replay(frames,saved,proposals),'observations verified',flush=True)
        ids = []
        measure(rec,frames,ticks,evaluation_labels(rec),matched_tracks=ids)
        for threshold in (.18,.14,.10,.06):
            correct = wrong = recovered = added_wrong = 0
            for tracks,ident in zip(proposals,ids):
                if ident is None:
                    continue
                label,candidate,margin = tracks[ident]
                if margin is not None and margin>=threshold:
                    label = candidate
                    recovered += int(label==actor)
                    added_wrong += int(label!=actor)
                correct += int(label==actor)
                wrong += int(bool(label) and label!=actor)
            missed = ids.count(None)
            yield dict(run=folder.name,actor=actor,phase=phase,coat=coat,threshold=threshold,
                       visible=len(ids),correct=correct,wrong=wrong,missed=missed,
                       abstained=len(ids)-correct-wrong-missed,recovered=recovered,added_wrong=added_wrong)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output')
    p.add_argument('runs',nargs='+')
    p.add_argument('--verify',help='compare against a direct retention replay')
    a = p.parse_args()
    if not all(r.isidentifier() for r in [a.output,*a.runs]) or len(a.runs)!=len(set(a.runs)):
        p.error('use distinct local experiment identifiers')
    if a.verify is not None and not a.verify.isidentifier():
        p.error('use a local verification run')
    verified = ROOT/a.verify if a.verify else None
    if verified and not read(verified/'params.json').get('retain'):
        p.error('expected a direct replay with --retain')
    result = [r for run in a.runs for r in study(ROOT/run,verified)]
    folder = ROOT/a.output
    folder.mkdir(exist_ok=False)
    table(folder/'clips.csv',result)
    totals = []
    for run in a.runs:
        for t in (.18,.14,.10,.06):
            data = [r for r in result if r['run']==run and r['threshold']==t]
            total = {k:sum(r[k] for r in data) for k in
                     ('visible','correct','wrong','missed','abstained','recovered','added_wrong')}
            totals.append(dict(run=run,threshold=t,**total))
            print(run,t,total['recovered'],'recovered',total['added_wrong'],'new wrong')
    table(folder/'summary.csv',totals)


if __name__=='__main__':
    main()
