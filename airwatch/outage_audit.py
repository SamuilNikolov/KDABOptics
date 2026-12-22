"""Reproduce paced burst inputs offline and audit every track crossing a camera gap."""
import argparse
from hashlib import sha256
import json

import cv2

from .infer import Network
from .paced_replay import evaluate
from .paced_report import load_run
from .recordings import evaluation_labels
from .run import Analyzer
from .score import table
from .track_audit import audit
from .weather_data import ROOT


def verify_reproduction(saved,actual):
    for old,new in zip(saved,actual,strict=True):
        if any(old.get(k)!=new.get(k) for k in ('frame','scene_s','status','decision','track','angle_deg')):
            raise ValueError('paced and offline replay disagree')
        if (old.get('prediction') or '')!=(new.get('prediction') or ''):
            raise ValueError('different published label')


def crossed(tracks,now,indices):
    """A raw tracker measurement can survive even if the type or ray is withheld."""
    for tr in tracks:
        if len(tr.history)<2 or tr.history[-1][0]!=now:
            continue
        previous = tr.history[-2][0]
        if now-previous<.35:
            continue
        yield dict(track=tr.ident,before=indices[previous],after=indices[now],
                   gap_ms=round((now-previous)*1000,4))


def associations(bridges,details):
    indexed = {(r['frame'],r['track']):r for r in details}
    if len(indexed)!=len(details):
        raise ValueError('duplicate track evidence')
    unique = set()
    for link in bridges:
        track = link['track']
        k = link['after'],track
        if k in unique or link['after']<=link['before']:
            raise ValueError('invalid crossing')
        unique.add(k)
        left = indexed.get((link['before'],track),{})
        right = indexed.get(k,{})
        a,b = left.get('reference'),right.get('reference')
        result = 'unresolved' if not a or not b else 'same' if a==b else 'switch'
        yield dict(**link,before_match=left.get('match','absent'),after_match=right.get('match','absent'),
                   before_actor=a,after_actor=b,identity=result,
                   before_label=left.get('visual'),after_label=right.get('visual'))


def replay(engine,rec,saved):
    indices = {float(t):i for i,t in enumerate(rec.scene)}
    samples,bridges,frames = [],[],[]
    for i,image in rec.frames():
        slot = saved[i]
        # Only the delivery schedule enters the replay. Do not seed decisions from the log.
        stamp = float(rec.scene[i])
        observations = []
        if slot['status']=='processed':
            observations = engine.step({0:rec.crop(image)},stamp)
            bridges.extend(crossed(engine.tracker.tracks,stamp,indices))
            frames.append(dict(frame=i,t=stamp,observations=observations))
        samples.append((dict(frame=i,scene_s=stamp,status=slot['status']),observations))
    actual = evaluate(samples,evaluation_labels(rec),rec.lenses[0].eye)
    verify_reproduction(saved,actual)
    stats,details = audit(rec.path,frames)
    links = list(associations(bridges,details))
    stats.update(crossings=len(links),**{key:sum(r['identity']==key for r in links)
                                         for key in ('same','switch','unresolved')})
    return stats,links,details


def weights(params):
    files = [ROOT/d/name for d,name in [('Robust811','detail.onnx'),('Edge811','mask.onnx'),
            ('TrafficMix811','outline.onnx'),('Standard811','mask.onnx'),('Standard811','outline.onnx')]]
    if params['hashes']!={p.relative_to(ROOT).as_posix():sha256(p.read_bytes()).hexdigest() for p in files}:
        raise ValueError('expected the same detector and mask pair as the paced run')
    return files


def summarize(records):
    """Frame observations and crossing events have different denominators."""
    totals = []
    for run in sorted({r['run'] for r in records}):
        trials = [r for r in records if r['run']==run]
        for actor in ['all']+sorted({r['actor'] for r in trials}):
            group = [r for r in trials if actor in ('all',r['actor'])]
            row = dict(run=run,actor=actor,clips=len(group))
            for k in ('n','observations','crossings','same','switch','unresolved','identity_changes',
                      'target','target_calls','target_correct','secondary','secondary_calls',
                      'secondary_correct','duplicate','duplicate_calls','edge','edge_calls',
                      'unexplained','unexplained_calls'):
                row[k] = sum(r[k] for r in group)
            if (row['same']+row['switch']+row['unresolved']!=row['crossings']
                    or sum(row[k] for k in ('target','secondary','duplicate','edge','unexplained'))
                    !=row['observations']):
                raise ValueError('inconsistent association counts')
            for kind in ('target','secondary'):
                row[kind+'_wrong'] = row[kind+'_calls']-row[kind+'_correct']
                row[kind+'_abstained'] = row[kind]-row[kind+'_calls']
            totals.append(row)
    return totals


def run(name,reference):
    params,trials = load_run(ROOT/name,reference)
    if 'burst' not in params['patterns'] or params['backend']!='cpu' or params['edge']!=1920:
        raise ValueError('expected paced Full HD CPU burst replay')
    cv2.setNumThreads(params['threads'])
    files = weights(params)
    net = Network(files[0],backend='cpu')
    if list(net.providers)!=params['providers']:
        raise ValueError('runtime providers differ')
    for key in sorted(trials):
        actor,phase,coat,pattern = key
        if pattern!='burst':
            continue
        rec = reference[key[:3]]
        engine = Analyzer(rec.lenses,net,segment=files[1],outline=files[2],sweep='rank',
                          crop_mode='polarity',history_s=6,pair=files[3:],recheck=True,
                          clutter_check=True,reference_gates=True,startup_margin=True,retain=True,
                          bridge_gaps=params.get('bridge_gaps',False),retry_gap=params.get('retry_gap',False),
                          sustain=params.get('sustain',False),motion_scale=params.get('motion_scale'))
        stats,links,details = replay(engine,rec,trials[key])
        if stats['actor']!=actor:
            raise ValueError('reference actor mismatch')
        meta = dict(run=name,phase=phase,coat=coat)
        print(name,actor,phase,coat,'crossings',len(links),'switches',stats['switch'],
              'unresolved',stats['unresolved'],flush=True)
        yield key,params,trials[key],dict(**meta,**stats),[dict(**meta,actor=actor,**r) for r in links],details


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a = p.parse_args()
    out = ROOT/a.name
    if (not all(s.isidentifier() for s in [a.name,*a.runs]) or len(set(a.runs))!=len(a.runs)
            or out.exists()):
        p.error('use a fresh output and unique local inputs')
    results,links,details,reference,settings = [],[],[],{},{}
    schedule = None
    for name in a.runs:
        times = {}
        for key,params,samples,summary,events,records in run(name,reference):
            settings[name] = params
            times[key] = [(r['scene_s'],r['status']) for r in samples]
            results.append(summary)
            links.extend(events)
            details.extend(dict(run=name,**r) for r in records)
        if schedule is not None and schedule!=times:
            raise ValueError('different delivery schedules')
        schedule = times
    totals = summarize(results)
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',totals)
    table(out/'clips.csv',results)
    if links:
        table(out/'links.csv',links)
    table(out/'associations.csv',details)
    (out/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
