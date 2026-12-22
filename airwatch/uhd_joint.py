"""Matched two-arm UHD replay. Decode once and alternate which analyzer runs first."""
import argparse
from hashlib import sha256
import json
import platform
from time import perf_counter_ns

import cv2
import numpy as np

from .capture_control import control_weights,input_hashes
from .infer import Network
from .recordings import evaluation_labels,read
from .run import Analyzer
from .score import table
from .sensor_delta import measure
from .source_delta import rows
from .uhd_replay import ANCHORS,OUTLINES
from .uhd_trial import matched,plan
from .weather_data import ROOT


ARMS = ('baseline','joint')


def replay(rec,analyzers):
    if tuple(analyzers)!=ARMS:
        raise ValueError('expected independent baseline and joint analyzers')
    results = {k:[] for k in ARMS}
    times = []
    frames = rec.frames(single_decoder=True)
    before = perf_counter_ns()
    for i,frame in frames:
        image = rec.crop(frame)
        decode_ms = (perf_counter_ns()-before)/1e6
        if i!=len(times):
            raise ValueError('skipped or repeated frame')
        order = ARMS if i%2==0 else ARMS[::-1]
        row = dict(frame=i,first=order[0],decode_ms=decode_ms)
        t = rec.scene[i]
        for key in order:
            start = perf_counter_ns()
            observations = analyzers[key].step({0:image},t)
            row[key+'_ms'] = (perf_counter_ns()-start)/1e6
            results[key].append(dict(frame=i,t=t,observations=observations))
        times.append(row)
        before = perf_counter_ns()
    if len(times)!=len(rec.scene):
        raise ValueError('incomplete frame stream')
    return results,times


def timing(times):
    for first in ('all',*ARMS):
        subset = [r for r in times if first=='all' or r['first']==first]
        if not subset:
            raise ValueError('missing order')
        elapsed = {k:np.array([r[k+'_ms'] for r in subset]) for k in ('decode',*ARMS)}
        if any(not np.isfinite(t).all() or (t<0).any() for t in elapsed.values()):
            raise ValueError('invalid duration')
        for k in ARMS:
            compute = elapsed[k]
            cost = compute+elapsed['decode']
            stats = {}
            for name,data in [('compute',compute),('decode',elapsed['decode']),('serial',cost)]:
                for q in (50,95):
                    stats[f'{name}_ms{q}'] = round(float(np.percentile(data,q)),4)
                stats[name+'_over_budget'] = int((data>1000/30).sum())
            yield dict(first=first,arm=k,frames=len(cost),**stats)


def arm_scores(rec,truth,observed,identity,bearing):
    # The type decision and matched bearing are checked against separate saved experiments.
    n = len(rec.scene)
    if not n==len(identity)==len(bearing)==len(observed):
        raise ValueError('incomplete reference')
    ticks = []
    for i,(a,b) in enumerate(zip(identity,bearing)):
        if (int(a['frame'])!=i or int(b['frame'])!=i or a['found']!=b['found'] or
                a['found'] not in ('True','False') or a['other_tracks']!=b['other_tracks'] or
                len(observed[i]['observations'])!=int(a['other_tracks'])+int(a['found']=='True')):
            raise ValueError('inconsistent reference frame or track counts')
        ticks.append(dict(frame=i,tick=rec.scene[i],scene_s=rec.scene[i],
                          found=a['found'],prediction=a['prediction']))
    angles,decisions = measure(rec,observed,ticks,truth)
    saved = np.array([float(r['angle']) if r['angle'] else np.nan for r in bearing])
    if not np.allclose(angles,saved,rtol=0,atol=2e-6,equal_nan=True):
        raise ValueError('different angular estimates')
    found = int(np.isfinite(angles).sum())
    correct = sum(label==truth['model'] for _,_,label in decisions)
    wrong = sum(bool(label) and label!=truth['model'] for _,_,label in decisions)
    return dict(correct=correct,wrong=wrong,missed=n-found,abstained=found-correct-wrong,
                angle_deg50=round(float(np.nanmedian(angles)),6),
                angle_deg95=round(float(np.nanpercentile(angles,95)),6))


def validated_inputs(anchor,outline):
    sa,so = (read(f/'settings.json') for f in (anchor,outline))
    if sa['modes']!=ANCHORS or so['modes']!=OUTLINES or any(
            sa[k]!=so[k] for k in ('first','cap','actor','source','inputs','weights','backend')):
        raise ValueError('incompatible component runs')
    _,_,_,control,trial = next(v for v in plan(sa['first'],sa['cap']) if v[0]==sa['actor'])
    rec,_ = matched(control,trial)
    weights = control_weights()
    hashes = {w.relative_to(ROOT).as_posix():sha256(w.read_bytes()).hexdigest() for w in weights}
    if hashes!=sa['weights'] or input_hashes(rec.path)!=sa['inputs'] or sa['backend']!='cpu':
        raise ValueError('different models, input data or backend')
    return rec,sa,weights


def analyzer(rec,net,weights,k):
    if k not in ARMS:
        raise ValueError('unknown arm')
    return Analyzer(rec.lenses,net,normalize=True,segment=weights[1],outline=weights[2],
                          sweep='rank',crop_mode='polarity',history_s=6,pair=weights[3:],
                          recheck=True,clutter_check=True,reference_gates=True,startup_margin=True,
                          retain=True,anchor_mode='native' if k=='joint' else None,
                          outline_sampling='grid' if k=='joint' else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--anchors',default='UHDAnchor811')
    p.add_argument('--outlines',default='UHDOutline811')
    args = p.parse_args()
    out = ROOT/args.name
    if not all(k.isidentifier() for k in vars(args).values()) or out.exists():
        p.error('provide local experiment names and a new destination')
    anchor,outline = ROOT/args.anchors,ROOT/args.outlines
    rec,sa,weights = validated_inputs(anchor,outline)
    cv2.setNumThreads(1)
    net = Network(weights[0],backend='cpu')
    engines = {k:analyzer(rec,net,weights,k) for k in ARMS}
    observations,durations = replay(rec,engines)
    truth = evaluation_labels(rec)
    def subset(folder,mode):
        return [r for r in rows(folder,'decisions.csv') if r['mode']==mode]
    stats = {}
    for arm in ARMS:
        types = subset(outline,'grid' if arm=='joint' else 'normalize')
        rays = subset(anchor,'detail' if arm=='joint' else 'normalize')
        stats[arm] = arm_scores(rec,truth,observations[arm],types,rays)
    report = [dict(**row,**stats[row['arm']]) for row in timing(durations) if row['first']=='all']
    meta = dict(**vars(args),backend=net.providers,opencv=cv2.__version__,system=platform.system(),
                inputs=sa['inputs'],weights=sa['weights'],actor=sa['actor'],refinements=engines['joint'].refined_anchors)
    out.mkdir(exist_ok=False)
    table(out/'frames.csv',durations)
    table(out/'timing.csv',list(timing(durations)))
    table(out/'summary.csv',report)
    (out/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    print(report)


if __name__=='__main__':
    main()
