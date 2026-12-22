"""Compare search scales on the same native UHD sensor exposures, one CPU replay at a time."""
import argparse
from hashlib import sha256
import json

import cv2
import numpy as np

from .capture_control import CASES,control_weights,replay,input_hashes,compare,paired_pose
from .infer import Network
from .recordings import read
from .score import table
from .sensor_delta import angle_stats
from .source_delta import decision,rows
from .uhd_trial import matched,plan
from .weather_data import ROOT


MODES = {'native':{},'half':{'half_detail':True},'normalize':{'normalize':True},
         'reference':{'reference_sweep':True}}
ANCHORS = {'normalize':{'normalize':True},
           'control':{'normalize':True,'anchor_mode':'control'},
           'detail':{'normalize':True,'anchor_mode':'native'}}
OUTLINES = {'normalize':{'normalize':True},
            'point':{'normalize':True,'outline_sampling':'point'},
            'grid':{'normalize':True,'outline_sampling':'grid'}}


def summarize(series,reports,modes=MODES):
    if list(series)!=list(modes) or set(reports)!=set(series):
        raise ValueError('incomplete search scale comparison')
    errors = [[r.get('angle',np.nan) for r in group] for group in series.values()]
    for (name,group),angles in zip(series.items(),angle_stats(errors),strict=True):
        score = reports[name]
        base = series[next(iter(modes))]
        counts = compare(base,group)
        if modes==ANCHORS:
            keys = ('found','candidate','visual_identified','visual_correct','prediction','score','other_tracks')
            if any(a.get(k)!=b.get(k) for a,b in zip(base,group,strict=True) for k in keys):
                raise ValueError('anchor refinement changed selection or type')
            angles.update(refined_all_tracks=score.get('refined_anchors',0))
        if modes==OUTLINES:
            keys = ('found','angle','anchor_px','rechecked','other_tracks')
            if any(a.get(k)!=b.get(k) for a,b in zip(base,group,strict=True) for k in keys):
                raise ValueError('outline sampling changed detection or bearing')
        if (score['timed_frames']!=len(group) or angles['found']!=score['found']
                or counts['other_correct']!=score['visual_correct']):
            raise ValueError('replay summary and frame decisions disagree')
        yield dict(mode=name,correct=counts['other_correct'],wrong=counts['other_wrong'],
                   missed=counts['other_missed'],abstained=counts['other_abstained'],
                   gains=counts['gains'],losses=counts['losses'],**angles,
                   ms50=score['ms50'],ms95=score['ms95'],over_budget=score['over_30hz_budget'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('source',help='three-size scores, or a verified scale replay for crop comparisons')
    p.add_argument('--first',type=int,default=2)
    p.add_argument('--cap',type=int,choices=(10,15,30),default=10)
    p.add_argument('--actor',choices=[a for a,_ in CASES],default='DA42')
    study = p.add_mutually_exclusive_group()
    study.add_argument('--anchors',action='store_true',help='compare native anchor crops to a verified scale replay')
    study.add_argument('--outlines',action='store_true',help='compare native silhouette crops at fixed detections')
    args = p.parse_args()
    if not args.name.isidentifier() or not args.source.isidentifier() or (ROOT/args.name).exists():
        p.error('use local experiment names and a new output directory')
    source = ROOT/args.source
    actor,phase,take,control,uhd = next(r for r in plan(args.first,args.cap) if r[0]==args.actor)
    rec,_ = matched(control,uhd)
    files = input_hashes(rec.path)
    weights = control_weights()
    hashes = {w.relative_to(ROOT).as_posix():sha256(w.read_bytes()).hexdigest() for w in weights}
    modes = ANCHORS if args.anchors else OUTLINES if args.outlines else MODES
    if modes!=MODES:
        settings = read(source/'settings.json')
        if (settings['modes']!=MODES or settings['inputs']!=files or settings['weights']!=hashes or
                any(settings[k]!=vars(args)[k] for k in ('first','actor','cap'))):
            raise ValueError('expected a matching verified scale replay')
        original = [decision(r) for r in rows(source,'decisions.csv') if r['mode']=='normalize']
    else:
        if (files!=read(source/'inputs.json').get(uhd[0]) or hashes!=read(source/'weights.json')):
            raise ValueError('changed recording or weights')
        original = [decision(r) for r in rows(source,'decisions.csv')
                    if (r['actor'],r['phase'],r['take'],r['edge'])==(actor,phase,str(take),'3840')]
    if len(original)!=540:
        raise ValueError('expected one saved baseline decision per frame')
    cv2.setNumThreads(1)
    net = Network(weights[0],backend='cpu')
    series,reports = {},{}
    paired,poses,frames = [],[],[]
    for name,options in modes.items():
        print(name,flush=True)
        report,group = replay(rec,net,weights,single_decoder=True,**options)
        if name==next(iter(modes)):
            # Match the previously saved baseline before interpreting any change.
            if any(decision({k:str(v) for k,v in row.items() if v is not None})!=saved
                   for row,saved in zip(group,original,strict=True)):
                raise ValueError('baseline replay changed')
        series[name],reports[name] = group,report
        paired.append(dict(mode=name,**compare(original,group)))
        poses.extend(dict(mode=name,**v) for v in paired_pose(original,group))
        frames.extend(dict(mode=name,**r) for r in group)
    summary = list(summarize(series,reports,modes))
    out = ROOT/args.name
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',summary)
    table(out/('native_pairs.csv' if modes==MODES else 'normalize_pairs.csv'),paired)
    table(out/'pose.csv',poses)
    table(out/'decisions.csv',frames)
    (out/'settings.json').write_text(json.dumps(dict(vars(args),inputs=files,weights=hashes,
        modes=modes,single_decoder=True,backend='cpu',opencv=cv2.__version__),indent=2),encoding='utf8')


if __name__=='__main__':
    main()
