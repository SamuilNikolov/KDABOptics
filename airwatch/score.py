"""Offline scoring. Only the evaluator has access to the reference poses."""
import argparse
import csv
import json
from time import perf_counter

import cv2
import numpy as np

from .recordings import Recording, evaluation_labels, STORE, WORK
from .infer import Network
from .images import SWEEPS
from .shape import CROP_MODES,motion_option
from .run import Analyzer
from .release import publication_options
from .geometry import unit, direction


def runway_view(lens):
    # Only the published fixed MicaPlex camera presets. Never consult aircraft labels.
    az = direction(lens.R[0])[0]
    if 250<=az<=255:
        return '07L'
    if 232<=az<=236:
        return '07R'
    raise ValueError('no runway assignment for this camera')


def assess(clip, net, stride=3, centerline=False, dump=None, method='silhouette',normalize=False,
           segment=None,outline=None,sweep='basic',crop_mode='native',history_s=1.2,*,exposures=None,pair=None,
           recheck=False,confirmations=0,clutter_check=False,reference_gates=False,reference_sweep=False,
           startup_margin=False,retain=False,sustain=False,motion_scale=None,half_detail=False,single_decoder=False,
           anchor_mode=None,outline_sampling=None,release_policy=None,outline_coverage=None,
           frame_margin=None,min_msl_m=None,residual_fallback=False,selective_fallback=False,motion_support=None,
           demand_fallback=False,guard_demand=False):
    rec = Recording(clip)
    lens = rec.lenses[0]
    truth = evaluation_labels(rec)
    kind = truth['model']
    # Conditional experiment only. The runway is supplied, never inferred from the report.
    runway = runway_view(lens) if centerline else None
    publication = {k:v for k,v in dict(release_policy=release_policy,frame_margin=frame_margin,
                                       min_msl_m=min_msl_m,outline_coverage=outline_coverage,
                                       motion_support=motion_support).items()
                   if v is not None}
    if residual_fallback:
        publication['residual_fallback'] = True
    if selective_fallback:
        publication['selective_fallback'] = True
    if demand_fallback:
        publication['demand_fallback'] = True
    if guard_demand:
        publication['guard_demand'] = True
    engine = Analyzer(rec.lenses,net,runway,method,normalize,segment,outline,sweep,crop_mode,history_s,
                      pair=pair,recheck=recheck,confirmations=confirmations,clutter_check=clutter_check,
                      reference_gates=reference_gates,reference_sweep=reference_sweep,startup_margin=startup_margin,
                      retain=retain,sustain=sustain,motion_scale=motion_scale,half_detail=half_detail,
                      anchor_mode=anchor_mode,outline_sampling=outline_sampling,**publication)
    times = []
    rows = []
    tracks = set()
    last = -1.
    predictions = []
    if exposures is not None:
        if stride!=1 or not exposures or not set(exposures)<=set(range(len(rec.scene))):
            raise ValueError('explicit frame selection requires a nonempty subset at stride one')
        stamps = [exposures[i] for i in sorted(exposures)]
        if not np.isfinite(stamps).all() or np.any(np.diff(stamps)<=0):
            raise ValueError('expected increasing selected timestamps')
    frames = rec.frames(stride,single_decoder=True) if single_decoder else rec.frames(stride)
    for i,frame in frames:
        if exposures is not None and i not in exposures:
            continue
        stamp = rec.scene[i] if exposures is None else exposures[i]
        if stamp<=last:
            continue
        last = stamp
        start = perf_counter()
        results = engine.step({0:rec.crop(frame)},stamp)
        times.append((perf_counter()-start)*1e3)
        if dump:
            predictions.append(dict(frame=i,t=stamp,observations=results))
        if not truth['visible'][i]:
            continue
        reference = truth['center'][i]
        size = truth['size'][i,0]
        # Association for scoring only. An extra track may be another aircraft.
        dist = [np.linalg.norm(r['center_px']-reference)/size for r in results]
        found = bool(dist and min(dist)<.25)
        row = dict(frame=i,found=found,other_tracks=len(dist)-int(found),identified=False,correct=False)
        rows.append(row)
        if not found:
            continue
        est = results[int(np.argmin(dist))]
        if recheck:
            row['rechecked'] = est['rechecked']
        tracks.add(est['track'])
        gt = truth['state'][i]
        direct = unit(gt[:3]-lens.eye)
        angle = np.degrees(np.arccos(np.clip(direct@est['ray_enu'],-1,1)))
        original = est.get('cnn_model',est['model']) if method in ('cnn','jet-hog') else None
        row.update(identified=bool(est['model']),correct=est['model']==kind,
                   visual_identified=bool(est['visual_model']),visual_correct=est['visual_model']==kind,
                   cnn_identified=bool(original),cnn_correct=original==kind,
                   candidate=est['candidate'],prediction=est['model'],score=est['score'],angle=angle,
                   anchor_px=np.linalg.norm(est['anchor_px']-truth['anchor'][i]))
        m = est['metric']
        if not m:
            continue
        attitude = est['attitude']
        row.update(range_pct=abs(m['range_m']/truth['distance'][i]-1)*100,
            err_m=np.linalg.norm(gt[:3]-m['enu_m']),height=abs(gt[2]-m['enu_m'][2]),
            heading=abs((attitude['heading_deg']-gt[3]+180)%360-180),
            pitch=abs(attitude['pitch_deg']-gt[4]),roll=abs(attitude['roll_deg']-gt[5]))
        if m['ground_speed_mps'] is not None and i>0 and rec.scene[i]>rec.scene[i-1]:
            v = (gt[:3]-truth['state'][i-1,:3])/(rec.scene[i]-rec.scene[i-1])
            row.update(speed=abs(m['ground_speed_mps']-np.linalg.norm(v[:2])),
                       climb=abs(m['vertical_speed_mps']-v[2]))
    if dump:
        dump.write_text(json.dumps(predictions,allow_nan=False))
    report = dict(clip=clip.parent.name+'/'+clip.name,actor=kind,runway=runway,frames=len(rows),
                  tracks=len(tracks),ms50=round(float(np.median(times)),2),
                  ms95=round(float(np.percentile(times,95)),2),ms99=round(float(np.percentile(times,99)),2),
                  timed_frames=len(times),over_30hz_budget=sum(ms>1000/30 for ms in times))
    report.update(method=method,sweep=sweep,crop_mode=crop_mode,history_s=history_s,stride=stride,
                  normalized=normalize)
    report.update(publication)
    if residual_fallback or selective_fallback or demand_fallback:
        report['backup_samples'] = engine.backup_samples
    if recheck:
        report.update(recheck=True,rechecked=sum(int(r.get('rechecked',0)) for r in rows))
    if confirmations:
        report['confirmations'] = confirmations
    if clutter_check:
        report['clutter_check'] = True
    if startup_margin:
        report['startup_margin'] = True
    if retain:
        report['retain'] = True
    if sustain:
        report['sustain'] = True
    if half_detail:
        report['half_detail'] = True
    if single_decoder:
        report['single_decoder'] = True
    if motion_scale is not None:
        report['motion_scale'] = motion_scale
    if pair:
        from pathlib import Path
        from hashlib import sha256
        report.update(pair_mask=sha256(Path(pair[0]).read_bytes()).hexdigest(),
                      pair_head=sha256(Path(pair[1]).read_bytes()).hexdigest())
    if exposures is not None:
        report['selected_exposures'] = len(exposures)
    for name in ['found','identified','correct','other_tracks','cnn_identified','cnn_correct',
                 'visual_identified','visual_correct']:
        if name.startswith('cnn_') and method not in ('cnn','jet-hog'):
            continue
        report[name] = sum(int(r.get(name,0)) for r in rows)
    for name in ['angle','anchor_px','range_pct','err_m','height','heading','pitch','roll','speed','climb']:
        values = [r[name] for r in rows if name in r]
        report[name+'_n'] = len(values)
        for q in [50,95]:
            report[name+str(q)] = round(float(np.percentile(values,q)),4) if values else None
    print(kind,len(rows),report['found'],report['identified'],report['correct'],'other',report['other_tracks'],
          'tracks',len(tracks),'angle',report['angle50'],'range %',report['range_pct50'],
          'alt',report['height50'],'speed',report['speed50'],'ms',report['ms50'],flush=True)
    if anchor_mode:
        report['refined_anchors'] = engine.refined_anchors
    return report,rows


def table(path, rows):
    with path.open('w',newline='',encoding='utf8') as f:
        out = csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        out.writeheader()
        out.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--groups',nargs='+',default=['M6','M7'])
    parser.add_argument('--stride',type=int,default=3)
    parser.add_argument('--backend',default='auto')
    parser.add_argument('--opencv-threads',type=int,choices=(1,2),default=2)
    parser.add_argument('--weights')
    parser.add_argument('--segment')
    parser.add_argument('--outline')
    parser.add_argument('--pair',nargs=2,metavar=('MASK','HEAD'))
    parser.add_argument('--sweep',choices=SWEEPS,default='basic')
    parser.add_argument('--crop-mode',choices=CROP_MODES,default='native')
    parser.add_argument('--history',type=float,default=1.2)
    parser.add_argument('--recheck',action='store_true')
    parser.add_argument('--confirmations',type=int,default=0)
    parser.add_argument('--clutter-check',action='store_true')
    parser.add_argument('--startup-margin',action='store_true')
    parser.add_argument('--retain',action='store_true')
    parser.add_argument('--sustain',action='store_true')
    publication_options(parser)
    motion_option(parser)
    parser.add_argument('--normalize',action='store_true')
    parser.add_argument('--method',choices=['silhouette','ridge','cnn','jet-hog'],default='silhouette')
    parser.add_argument('--centerline',action='store_true')
    parser.add_argument('--save',action='store_true')
    parser.add_argument('--name',default='score')
    args = parser.parse_args()
    if args.guard_demand and not (args.demand_fallback and args.sustain):
        parser.error('--guard-demand requires --demand-fallback and --sustain')
    cv2.setNumThreads(args.opencv_threads)
    net = Network(args.weights,backend=args.backend)
    print(net.providers)
    folder = WORK/args.name
    folder.mkdir(exist_ok=True,parents=True)
    summaries,allrows = [],[]
    for group in args.groups:
        for p in sorted(STORE.glob(group+'*/*/Live.mp4')):
            key = p.parent.parent.name+'_'+p.parent.name
            report,rows = assess(p.parent,net,args.stride,args.centerline,
                                 folder/(key+'.json') if args.save else None,args.method,args.normalize,
                                 args.segment,args.outline,args.sweep,args.crop_mode,args.history,
                                 pair=args.pair,recheck=args.recheck,confirmations=args.confirmations,
                                 clutter_check=args.clutter_check,startup_margin=args.startup_margin,
                                 retain=args.retain,sustain=args.sustain,motion_scale=args.motion_scale,
                                 release_policy=args.release_policy,outline_coverage=args.outline_coverage,
                                 motion_support=args.motion_support,
                                 frame_margin=args.frame_margin,min_msl_m=args.min_msl_m,
                                 residual_fallback=args.residual_fallback,selective_fallback=args.selective_fallback,
                                 demand_fallback=args.demand_fallback,guard_demand=args.guard_demand)
            report['opencv_threads'] = cv2.getNumThreads()
            summaries.append(report)
            allrows.extend(dict(clip=key,**r) for r in rows)
    if not summaries:
        raise FileNotFoundError('No recorded passes. Extract KDAB-Review.zip into your repository.')
    table(folder/'summary.csv',summaries)
    table(folder/'frames.csv',allrows)


if __name__=='__main__':
    main()
