"""Offline diagnostic. Apply the same stock tracking windows to five matched renders."""
import argparse
from hashlib import sha256
import json

import cv2
import numpy as np

from .capture_control import conditions,verify_source
from .images import Sweep
from .material_trials import AIRFRAMES,COATS,PASSES,setup,verify
from .motion_calibration import calibrate
from .recordings import MODELS,Recording,read,evaluation_labels
from .refine import patch
from .score import table
from .sensor_delta import camera,config,measure,validate_clock
from .decision_timeline import rows
from .shape import Shape,silhouette
from .weather_data import ROOT


def networks(params,scale):
    paths = [ROOT/f/name for f,name in [('Edge811','mask.onnx'),('TrafficMix811','outline.onnx'),
                                         ('Standard811','mask.onnx'),('Standard811','outline.onnx')]]
    entries = [params['segment'],params['outline'],*params['pair']]
    for path,expected in zip(paths,entries,strict=True):
        if sha256(path.read_bytes()).hexdigest()!=expected['sha256']:
            raise ValueError('silhouette weights differ from the stock replay')
    return dict(primary=Shape(*paths[:2],'polarity'),independent=Shape(*paths[:2],'polarity',motion_scale=scale),
                secondary=Shape(*paths[2:],'native'))


def apply_windows(planes,observations,models):
    results = {}
    for box in observations:
        key = box['track']
        if key in results or not np.isfinite([*box['center_px'],box['width_px']]).all() or box['width_px']<=0:
            raise ValueError('invalid or duplicate stock detection')
        crop = [patch(p,*box['center_px'],box['width_px']) for p in planes]
        outputs = {}
        for name,model in models.items():
            mask,scores = model.predict(*crop)
            outline = silhouette(mask)>0
            if outline.any()!=(scores is not None):
                raise ValueError('inconsistent outline')
            outputs[name] = outline,scores
        results[key] = outputs
    return results


def transfer(rec,stock,models):
    # A basic sweep returns precisely the pre-filter residual used by rank.
    # Every stock track goes through every branch before scoring sees labels.
    sweep = Sweep('basic')
    results = {}
    for i,frame in rec.frames():
        if i!=stock[i]['frame'] or abs(stock[i]['t']-rec.scene[i])>1.1e-8:
            raise ValueError('different stock time')
        planes = sweep.update(rec.crop(frame),float(rec.scene[i]))
        if i and i%15==0:
            if planes is None:
                raise ValueError('insufficient residual history')
            results[i] = apply_windows(planes,stock[i]['observations'],models)
    if list(results)!=list(range(15,540,15)):
        raise ValueError('incomplete sampling')
    return results


def difference(scores,actor):
    if scores is None:
        return None
    other, = [k for k in AIRFRAMES if k!=actor]
    return float(scores[MODELS.index(actor)])-float(scores[MODELS.index(other)])


def summarize(outputs,targets,actor):
    """Common valid silhouettes per stock/variant pair and across all branches."""
    if set(outputs)!=set(COATS):
        raise ValueError('missing finish')
    stock = outputs['stock']
    times = [i for i in stock if targets[i] is not None]
    for coat in COATS:
        records = [(stock[i][targets[i]],outputs[coat][i][targets[i]]) for i in times]
        common = [(a,b) for a,b in records if all(s is not None for r in (a,b) for _,s in r.values())]
        for name in ('primary','independent','secondary'):
            valid = sum(a[name][1] is not None and b[name][1] is not None for a,b in records)
            shifts,ious,stock_gap,gap = [],[],[],[]
            for a,b in common:
                left,x = a[name]
                right,y = b[name]
                ious.append(np.count_nonzero(left & right)/np.count_nonzero(left | right))
                stock_gap.append(difference(x,actor))
                gap.append(difference(y,actor))
                shifts.append(gap[-1]-stock_gap[-1])
            def median(values):
                return round(float(np.median(values)),6) if len(values) else None
            yield dict(coat=coat,branch=name,sampled=len(stock),stock_localized=len(times),
                       valid_pairs=valid,common=len(common),iou50=median(ious),
                       stock_gap50=median(stock_gap),gap50=median(gap),
                       shift50=median(shifts),abs_shift50=median(np.abs(shifts)),
                       other_leads=sum(v<0 for v in gap))


def inspect(folder,actor,phase,scale):
    sig,edge,norm,alt = config(folder,actor,phase)
    if edge!=1920 or norm or alt or sig['sweep']!='rank' or sig['crop_mode']!='polarity':
        raise ValueError('expected native ranked Full HD paired silhouettes')
    models = networks(sig,scale)
    stock = read(folder/f'{actor}_{phase}_stock.json')
    outputs = {}
    for coat in COATS:
        rec = Recording(verify(setup(actor,phase,coat,sig['take'],True,edge)))
        validate_clock(rec.scene,rec.serials)
        info = read(rec.path/'trial.json')
        verify_source(info,1024)
        settings = conditions(info)
        settings.pop('diamond_paint',None)
        if coat=='stock':
            reference,meta = rec,settings
        if (rec.fps!=30 or rec.lenses[0].w!=edge or settings!=meta
                or not np.array_equal(reference.scene,rec.scene)
                or not np.allclose(camera(rec),camera(reference),rtol=0,atol=1.e-6)):
            raise ValueError('unmatched exposure')
        outputs[coat] = transfer(rec,stock,models)
        print(actor,phase,coat,'sampled',len(outputs[coat]),flush=True)
    ticks = [r for r in rows(folder,'ticks.csv')
             if (r['actor'],r['phase'],r['coat'])==(actor,phase,'stock')]
    targets = []
    measure(reference,stock,ticks,evaluation_labels(reference),matched_tracks=targets)
    for row in summarize(outputs,targets,actor):
        yield dict(run=folder.name,actor=actor,phase=phase,**row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('departure')
    p.add_argument('landing')
    p.add_argument('calibration')
    a = p.parse_args()
    if not all(s.isidentifier() for s in vars(a).values()) or (ROOT/a.name).exists():
        p.error('expected local identifiers and fresh output')
    cv2.setNumThreads(1)
    calibration = read(ROOT/a.calibration/'motion.json')
    if calibration!=calibrate():
        raise ValueError('motion calibration mismatch')
    results = []
    for phase in PASSES:
        for actor in AIRFRAMES:
            results.extend(inspect(ROOT/getattr(a,phase),actor,phase,calibration['motion_scale']))
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'transfer.csv',results)
    (folder/'settings.json').write_text(json.dumps(dict(vars(a),motion_scale=calibration['motion_scale'],
                                                       stride=15),indent=2),encoding='utf8')


if __name__=='__main__':
    main()
