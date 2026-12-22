"""Counterbalanced single-eye captures for two contrasting development maneuvers."""
import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from shutil import disk_usage

import cv2
import numpy as np

from .infer import Network
from .material_trials import setup,verify
from .recordings import Recording,STORE,evaluation_labels,read
from .score import assess,table
from .sensor_delta import angle_stats,camera,validate_clock
from .weather_data import ROOT

CASES = (('DA42','departure'),('DA62','landing'))
SIZES = (1280,1920)


def schedule(first,cube=1024):
    if cube not in (1024,1120):
        raise ValueError('unsupported detail source')
    if not 2<=first<=98:
        raise ValueError('use two fresh take numbers starting at 2 through 98')
    for k,(actor,phase) in enumerate(CASES):
        for j in range(2):
            for edge in (SIZES if (j+k)%2==0 else SIZES[::-1]):
                take = first+j
                args = setup(actor,phase,'blue',take,True,edge)
                if cube!=1024:
                    args[0] += f'_C{cube}'
                    args[args.index('--cube')+1] = str(cube)
                yield actor,phase,take,edge,args


def conditions(metadata):
    """Absolute publication times change, optical and weather settings must match."""
    def stable(d):
        return {k:stable(v) if isinstance(v,dict) else v for k,v in d.items() if k!='t'}
    signature = stable({k:v for k,v in metadata.items() if k not in ('stats','edge','lenses')})
    if 'lenses' in metadata:
        # Geometric calibration is separately checked in units of sensor widths.
        signature['response'] = {k:v for k,v in metadata['lenses']['cam0'].items()
                                 if k not in ('height','f_px','format_t','cx','cy','moving_samples_across',
                                              'enu','forward','right','up')}
    return signature


def verify_source(info,cube):
    lens = info['lenses']['cam0']
    multiple = 4 if info.get('edge')==3840 else 2
    if (info['cube']!=cube or info['fleet_cube']!=cube or lens['direct'] is not True
            or lens['cached_detail'] is not True or lens['moving_samples_across']!=multiple*cube):
        raise ValueError('unexpected detail capture source')


def input_hashes(path):
    """Bind each score to the actual encoded pixels, frame times and camera record."""
    result = {}
    for name in ('Live.mp4','film.json','trial.json','timestamps.csv'):
        with (path/name).open('rb') as f:
            digest = sha256()
            for chunk in iter(lambda:f.read(1024*1024),b''):
                digest.update(chunk)
            result[name] = digest.hexdigest()
    return result


def timing(info,timestamps):
    stats = info['stats']
    if stats.get('first_eye_only') is not True:
        raise ValueError('full atlas transfer cannot be paired with first-eye transfer')
    if stats['n']!=541 or timestamps.shape!=(541,6) or not np.isfinite(timestamps).all():
        raise ValueError('expected 540 recorded exposures and one closing timestamp')
    capture,publish,receive,scene,serial,ue_frame = timestamps.T
    if (np.any(capture>publish) or np.any(publish>receive)
            or np.any(np.diff(timestamps,axis=0)<=0) or stats['skipped'] or stats['gpu_skips']
            or not np.all(np.diff(serial)==1)
            or not np.allclose(scene-scene[0],np.arange(541)/30,atol=1.1e-8,rtol=0)):
        raise ValueError('incomplete or reordered render stream')
    latency = (receive-capture)*1000
    if (abs(np.percentile(latency,95)-stats['p95_age_ms'])>.001 or
            abs(540/(receive[-1]-receive[0])-stats['delivery_fps'])>.001):
        raise ValueError('capture statistics disagree with timestamps')
    result = dict(delivery_fps=round(stats['delivery_fps'],4),wall_speed=round(stats['wall_speed'],5))
    for prefix,values in [('readback',publish-capture),('reader',receive-publish),
                          ('age',receive-capture),('gap',np.diff(receive))]:
        for q in (50,95):
            result[f'{prefix}_ms{q}'] = round(float(np.percentile(values*1000,q)),4)
    return result


def check(args,edge):
    rec = Recording(verify(args))
    validate_clock(rec.scene,rec.serials)
    if rec.fps!=30 or set(rec.lenses)!={0} or rec.lenses[0].w!=edge:
        raise ValueError('unexpected active camera')
    info = read(rec.path/'trial.json')
    verify_source(info,int(args[args.index('--cube')+1]))
    raw = np.loadtxt(rec.path/'timestamps.csv',delimiter=',',skiprows=1)
    stats = timing(info,raw)
    if (not np.array_equal(raw[:540,3],rec.scene)
            or not np.array_equal(raw[:540,4],rec.serials)):
        raise ValueError('video and capture stream disagree')
    return rec,conditions(info),stats


def validate_pair(left,right):
    if (len(left)!=len(right) or not left or
            any(a['frame']!=i or b['frame']!=i for i,(a,b) in enumerate(zip(left,right)))):
        raise ValueError('mismatched exposures')


def paired_pose(left,right):
    """Conditional frontal-span accuracy, with availability separate from error."""
    validate_pair(left,right)
    fields = {'range_pct':'range_pct','err_m':'position_m','height':'height_m',
              'heading':'heading_deg','pitch':'pitch_deg','roll':'roll_deg'}
    def samples(group):
        selected = {}
        for r in group:
            if not r.get('visual_correct') or not r.get('correct'):
                continue
            if not any(k in r for k in fields):
                continue
            if not all(k in r and np.isfinite(r[k]) and r[k]>=0 for k in fields):
                raise ValueError('incomplete or invalid pose error')
            selected[r['frame']] = r
        return selected
    a,b = samples(left),samples(right)
    common = sorted(a.keys() & b.keys())
    for key,unit in fields.items():
        row = dict(measure=unit,frames=len(left),base_available=len(a),other_available=len(b),
                   paired=len(common))
        for side,values in [('base',a),('other',b)]:
            data = [values[i][key] for i in common]
            for q in (50,95):
                row[f'{side}_{q}'] = round(float(np.percentile(data,q)),6) if data else None
        yield row


def compare(left,right):
    validate_pair(left,right)
    result = {}
    for side,group in [('base',left),('other',right)]:
        n = len(group)
        found = sum(r['found'] for r in group)
        accepted = sum(bool(r.get('visual_identified')) for r in group)
        correct = sum(bool(r.get('visual_correct')) for r in group)
        result.update({side+'_correct':correct,side+'_wrong':accepted-correct,
                       side+'_missed':n-found,side+'_abstained':found-accepted})
    def label(r):
        return r['candidate'] if r.get('visual_identified') else ''
    a,b = angle_stats([[r.get('angle',np.nan) for r in group] for group in (left,right)])
    return dict(**result,common=a['paired'],base_angle95=a['paired_deg95'],other_angle95=b['paired_deg95'],
                gains=sum(not x.get('visual_correct') and bool(y.get('visual_correct')) for x,y in zip(left,right)),
                losses=sum(not y.get('visual_correct') and bool(x.get('visual_correct')) for x,y in zip(left,right)),
                changes=sum(label(x)!=label(y) for x,y in zip(left,right)))


def common_errors(series):
    """Every column for a measure uses exactly the same frame indices at every resolution."""
    if set(series)!={1280,1920,3840}:
        raise ValueError('expected three sensor widths')
    for group in series.values():
        validate_pair(series[1280],group)
    for key,unit in [('angle','angle_deg'),('range_pct','range_pct'),('height','height_m'),('err_m','position_m')]:
        def usable(row):
            if key not in row:
                return False
            if not np.isfinite(row[key]) or row[key]<0:
                raise ValueError('invalid error')
            if key=='angle':
                return row['found']
            return row.get('visual_correct') and row.get('correct')
        indices = [i for i in range(len(series[1280])) if all(usable(g[i]) for g in series.values())]
        for edge,group in sorted(series.items()):
            values = [group[i][key] for i in indices]
            yield dict(edge=edge,measure=unit,frames=len(group),common=len(indices),
                       median=round(float(np.median(values)),6) if values else None,
                       p95=round(float(np.percentile(values,95)),6) if values else None)


def control_weights():
    return [ROOT/model/file for model,file in [('Robust811','detail.onnx'),('Edge811','mask.onnx'),
            ('TrafficMix811','outline.onnx'),('Standard811','mask.onnx'),('Standard811','outline.onnx')]]


def replay(rec,net,weights,**options):
    return assess(rec.path,net,1,segment=weights[1],outline=weights[2],sweep='rank',
                  crop_mode='polarity',history_s=6,pair=weights[3:],recheck=True,
                  clutter_check=True,reference_gates=True,startup_margin=True,retain=True,**options)


def score(name,first,cube=1024,*,uhd_trials=None):
    runs = list(schedule(first,cube))
    sizes = SIZES
    if uhd_trials is not None:
        # Re-run the same frozen weights on all three sensor sizes together.
        # A slower UHD wall clock is allowed. The scene clock may never change.
        if cube!=1120 or not uhd_trials:
            raise ValueError('expected UHD pairs for the 1120 control')
        selected = {(actor,phase,take):args for actor,phase,take,_,args in uhd_trials}
        runs = [r for r in runs if r[:3] in selected]
        if len(selected)!=len(uhd_trials) or len(runs)!=2*len(selected):
            raise ValueError('duplicate or unmatched UHD capture')
        runs.extend((*key,3840,args) for key,args in selected.items())
        sizes = (*SIZES,3840)
    weights = control_weights()
    cv2.setNumThreads(1)
    net = Network(weights[0],backend='cpu')
    captures,comparisons,poses,frames = [],[],[],[]
    def compare_trials(actor,phase,comparison,take,a,b):
        key = dict(actor=actor,phase=phase,comparison=comparison,take=take)
        comparisons.append({**key,**compare(a,b)})
        poses.extend({**key,**row} for row in paired_pose(a,b))
    reference = {}
    trials = defaultdict(dict)
    inputs = {}
    for order,(actor,phase,take,edge,args) in enumerate(runs,1):
        rec,meta,stats = check(args,edge)
        inputs[args[0]] = input_hashes(rec.path)
        summary,decisions = replay(rec,net,weights)
        truth = evaluation_labels(rec)
        other,settings,state = reference.setdefault(actor,(rec,meta,truth['state']))
        if (truth['model']!=actor or not truth['visible'].all() or len(decisions)!=540
                or not np.array_equal(state,truth['state']) or settings!=meta
                or not np.array_equal(rec.scene,other.scene)
                or not np.allclose(camera(rec),camera(other),atol=1e-6,rtol=0)):
            raise ValueError('unmatched aircraft, conditions, camera or scene time')
        trials[actor][take,edge] = decisions
        frames.extend(dict(order=order,actor=actor,phase=phase,take=take,edge=edge,**row)
                      for row in decisions)
        captures.append(dict(order=order,actor=actor,phase=phase,take=take,edge=edge,cube=cube,
                             moving_samples=(4 if edge==3840 else 2)*cube,**stats,
                             compute95_ms=summary['ms95'],over_budget=summary['over_30hz_budget']))
        print(args[0],stats['delivery_fps'],summary['ms95'],flush=True)
    common = []
    for actor,phase in CASES:
        takes = sorted({t for t,e in trials[actor]})
        for take in takes:
            if 3840 in sizes:
                common.extend(dict(actor=actor,phase=phase,take=take,**r)
                              for r in common_errors({e:trials[actor][take,e] for e in sizes}))
            for lo,hi in combinations(sizes,2):
                label = f'{lo*9//16}p_to_{hi*9//16}p'
                compare_trials(actor,phase,label,take,trials[actor][take,lo],trials[actor][take,hi])
        if len(takes)==2:
            for edge in sizes:
                a,b = [trials[actor][t,edge] for t in takes]
                compare_trials(actor,phase,'repeat_'+str(edge),first,a,b)
    folder = ROOT/name
    folder.mkdir(exist_ok=False)
    hashes = {w.relative_to(ROOT).as_posix():sha256(w.read_bytes()).hexdigest() for w in weights}
    (folder/'weights.json').write_text(json.dumps(hashes,indent=2),encoding='utf8')
    (folder/'inputs.json').write_text(json.dumps(inputs,indent=2),encoding='utf8')
    table(folder/'capture.csv',captures)
    table(folder/'paired.csv',comparisons)
    table(folder/'pose.csv',poses)
    table(folder/'decisions.csv',frames)
    if common:
        table(folder/'common.csv',common)


def main():
    from overnight import parse_trial,run_trial
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--first',type=int,default=2)
    p.add_argument('--cube',type=int,choices=(1024,1120),default=1024)
    p.add_argument('--capture',action='store_true')
    p.add_argument('--score',help='score the completed recordings in a fresh output folder')
    a = p.parse_args()
    if a.score and (not a.score.isidentifier() or (ROOT/a.score).exists()):
        p.error('use a new local results folder')
    for _,_,_,edge,args in schedule(a.first,a.cube):
        parse_trial(args)
        print(args[0],flush=True)
        if not a.capture:
            continue
        if not (STORE/args[0]).exists():
            if disk_usage(STORE).free<12*1024**3:
                raise RuntimeError('less than 12 GiB free')
            run_trial(args,scheduled=False)
        check(args,edge)
    if a.score:
        score(a.score,a.first,a.cube)


if __name__=='__main__':
    main()
