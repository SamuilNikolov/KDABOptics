"""Run all body finishes on one time grid selected before any visual inference."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np

from .images import SWEEPS
from .infer import Network
from .material_eval import compare
from .material_trials import setup,verify,COATS,AIRFRAMES,PASSES
from .recordings import Recording
from .release import publication_options
from .score import assess,table
from .shape import CROP_MODES,motion_option
from .weather_data import ROOT


FALLBACKS = ('residual_fallback','selective_fallback','demand_fallback')
RELEASE_SETTINGS = ('release_policy','frame_margin','min_msl_m','outline_coverage','motion_support',
                    'guard_demand',*FALLBACKS)


def release_settings(opts):
    """Preserve earlier signatures when no release filter was requested, including explicit zero bounds."""
    return {k:v for k in RELEASE_SETTINGS if (v:=getattr(opts,k,None)) is not None and v is not False}


def validate_release(opts):
    if opts.guard_demand and not (opts.demand_fallback and opts.sustain):
        raise ValueError('--guard-demand requires --demand-fallback and --sustain')
    if any(getattr(opts,k) for k in FALLBACKS) and (not opts.pair or opts.sweep!='slow_search'):
        raise ValueError('motion fallback needs paired slow_search outlines')
    if opts.motion_support is not None and (not opts.clutter_check or not 0<opts.motion_support<=1):
        raise ValueError('motion support needs clutter checking and a fraction in (0, 1]')
    if opts.outline_coverage is not None and not 0<opts.outline_coverage<=1:
        raise ValueError('expected outline coverage in (0, 1]')
    if opts.frame_margin is not None and not 0<=opts.frame_margin<=.5:
        raise ValueError('expected frame margin in [0, 0.5]')
    if opts.min_msl_m is not None and not np.isfinite(opts.min_msl_m):
        raise ValueError('expected a finite site floor')
    if opts.release_policy and (not opts.startup_margin or not opts.pair or not opts.history>=3.5):
        raise ValueError('release policies need paired outlines with startup margin and >=3.5 s history')


def common_grid(series,hz=10,skew=.04):
    """Keep a tick only when every camera run has a nearby real exposure.

    Bound total spread between runs as well as distance from the grid. Never
    repeat a video frame, interpolate an image or select on detection success.
    """
    if not series or not 0<hz<=60 or not 0<skew<.5/hz:
        raise ValueError('tolerance must be below half a grid interval')
    times = [np.asarray(t,float) for t in series]
    for t in times:
        if t.ndim!=1 or not len(t) or not np.isfinite(t).all() or np.any(np.diff(t)<0):
            raise ValueError('invalid scene clock')
    begin = int(np.ceil(max(t[0] for t in times)*hz))
    # Timestamps in the CSV have eight fractional digits. Account for rounding
    # at the last period boundary when subtracting two serialized times.
    end = int(np.floor((min(t[-1] for t in times)+1.1e-8)*hz))
    grid = np.arange(begin,end+1)/hz
    selected = []
    # Minimize spread jointly. Independently snapping to the nearest frame can
    # choose opposite sides of a tick even when well-aligned frames exist.
    for tick in grid:
        best = None
        for lower in sorted({s for t in times for s in
                             t[t.searchsorted(tick-skew):t.searchsorted(tick+skew,'right')]}):
            ids = [t.searchsorted(lower) for t in times]
            if any(i==len(t) for i,t in zip(ids,times)):
                continue
            stamps = np.array([t[i] for t,i in zip(times,ids)])
            if stamps.max()>tick+skew or np.ptp(stamps)>skew:
                continue
            # First prefer close agreement, then proximity to the nominal time.
            cost = (round(float(np.ptp(stamps)),4),float(np.mean(abs(stamps-tick))))
            if best is None or cost<best[0]:
                best = cost,ids,stamps
        if best is not None:
            selected.append((tick,best[1],best[2]))
    if not selected:
        raise ValueError('no simultaneous exposures')
    ticks,indices,observed = zip(*selected)
    return np.array(ticks),np.array(indices).T,np.array(observed).T,len(grid)


def prepare(actor,phase,take,hz,skew,stepped=False,edge=1280):
    recs = [Recording(verify(setup(actor,phase,c,take,stepped,edge))) for c in COATS]
    lens = recs[0].lenses[0]
    for rec in recs[1:]:
        other = rec.lenses[0]
        if (other.spec!=lens.spec or not np.allclose(other.eye,lens.eye,atol=1e-5,rtol=0)
                or not np.allclose(other.R,lens.R,atol=1e-5,rtol=0)):
            raise ValueError('camera changed between passes')
    origin = max(r.scene[0] for r in recs) if stepped else 0.
    grid,indices,observed,n = common_grid([r.scene-origin for r in recs],hz,skew)
    return recs,grid+origin,indices,observed+origin,n


def quality(grid,n,hz):
    # Detect sparse or truncated trials independently of the classifier. A
    # 350 ms hole retires live tracks, even with nominal timestamps.
    return (n>=16*hz and len(grid)>=.80*n and len(grid)>1 and
            float(np.diff(grid).max())<.35)


def stability(actor,phase,labels):
    """Require correct calls under every finish at the very same scene time."""
    if set(labels)!=set(COATS):
        raise ValueError('expected stock, repeat and three material variants')
    y = np.stack([labels[k] for k in COATS])
    if y.ndim!=2 or not y.shape[1]:
        raise ValueError('expected at least one tick')
    all_called = np.all(y!='',axis=0)
    stable = np.all(y==y[0],axis=0)
    controls = (y[0]==actor)&(y[-1]==actor)
    paint_wrong = np.any((y[1:-1]!='')&(y[1:-1]!=actor),axis=0)
    all_correct = np.all(y==actor,axis=0)
    return dict(actor=actor,phase=phase,visible=y.shape[1],
                all_answered=int(all_called.sum()),
                all_correct=int(all_correct.sum()),
                stable_wrong=int((all_called&stable&~all_correct).sum()),
                mixed_labels=int((all_called&~stable).sum()),
                both_controls_correct=int(controls.sum()),
                variant_error_after_controls=int((controls&paint_wrong).sum()),
                variant_missing_only_after_controls=int((controls&~paint_wrong&~all_correct).sum()))


def audit_ticks(frames):
    groups = {}
    for row in frames:
        key = row['actor'],row['phase']
        ticks = groups.setdefault(key,{}).setdefault(row['coat'],{})
        tick = float(row['tick'])
        if tick in ticks:
            raise ValueError('duplicate tick')
        ticks[tick] = row['prediction']
    out = []
    for (actor,phase),coats in groups.items():
        grid = sorted(coats['stock'])
        if any(sorted(ticks)!=grid for ticks in coats.values()):
            raise ValueError('time grid differs')
        out.append(stability(actor,phase,{k:[ticks[t] for t in grid] for k,ticks in coats.items()}))
    return out


def group(actor,phase,net,opts):
    recs,grid,indices,observed,n = prepare(actor,phase,opts.take,opts.hz,opts.skew_ms/1000,opts.stepped,opts.edge)
    if not quality(grid,n,opts.hz):
        raise ValueError(f'{actor} {phase} failed the shared timing check. Inspect --check before scoring.')
    summaries = []
    decisions = []
    by_tick = []
    for coat,rec,idx,actual in zip(COATS,recs,indices,observed):
        clock = actual if opts.clock=='measured' else grid
        selection = dict(zip(idx.tolist(),clock.tolist()))
        dump = ROOT/opts.name/f'{actor}_{phase}_{coat}.json' if opts.save else None
        summary,results = assess(rec.path,net,1,segment=opts.segment,outline=opts.outline,
                                 dump=dump,normalize=opts.normalize,reference_gates=opts.reference_gates,
                                 reference_sweep=opts.reference_sweep,startup_margin=opts.startup_margin,retain=opts.retain,
                                 sustain=opts.sustain,motion_scale=opts.motion_scale,
                                 anchor_mode=opts.anchor_mode,outline_sampling=opts.outline_sampling,
                                 sweep=opts.sweep,crop_mode=opts.crop_mode,exposures=selection,
                                 pair=opts.pair,history_s=opts.history,recheck=opts.recheck,
                                 confirmations=opts.confirmations,clutter_check=opts.clutter_check,
                                 **release_settings(opts))
        summaries.append(summary)
        by_tick.append({r['frame']:r for r in results})
    # Restrict comparisons to common visibility only after scoring every selected frame.
    mask = np.array([all(idx[k] in rows for rows,idx in zip(by_tick,indices)) for k in range(len(grid))])
    if not mask.any():
        raise ValueError('no shared visibility')
    outcomes = []
    for coat,rows,idx,actual in zip(COATS,by_tick,indices,observed):
        selected = [rows[i] for i in idx[mask]]
        labels = np.array([r['candidate'] if r.get('visual_identified') else '' for r in selected])
        found = np.array([r['found'] for r in selected])
        outcomes.append((grid[mask],labels,found))
        for i,t,stamp,seen,label in zip(idx[mask],grid[mask],actual[mask],found,labels):
            decisions.append(dict(actor=actor,phase=phase,coat=coat,take=opts.take,frame=i,tick=t,scene_s=stamp,
                                  found=seen,prediction=label))
    rows = []
    for coat,series,actual,summary in zip(COATS,outcomes,observed,summaries):
        stats = compare(outcomes[0],series,actor)
        # compare() aligns the shared tick labels. Record the actual frame offset here.
        stats['max_offset_ms'] = round(float(abs(actual[mask]-observed[0,mask]).max())*1000,3)
        rows.append(dict(actor=actor,phase=phase,coat=coat,take=opts.take,clock=opts.clock,hz=opts.hz,grid=n,
                         kept=len(grid),max_gap_s=round(float(np.diff(grid).max()),3),
                         ms95=summary['ms95'],ms99=summary['ms99'],timed_frames=summary['timed_frames'],
                         over_30hz_budget=summary['over_30hz_budget'],opencv_threads=cv2.getNumThreads(),**stats))
        if 'backup_samples' in summary:
            rows[-1].update(backup_samples=summary['backup_samples'],ms50=summary['ms50'])
    return rows,decisions


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name',nargs='?')
    p.add_argument('--take',type=int,default=1)
    p.add_argument('--stepped',action='store_true')
    p.add_argument('--edge',type=int,choices=(1280,1536,1920),default=1280)
    p.add_argument('--normalize',action='store_true',help='score using the 1280-wide recognition path')
    p.add_argument('--anchor-mode',choices=('control','native'))
    p.add_argument('--outline-sampling',choices=('point','grid'))
    p.add_argument('--reference-gates',action='store_true',help='measure minimum type width and motion in 1280-wide pixels')
    p.add_argument('--reference-sweep',action='store_true',help='rank peaks at 1280 and classify native crops')
    p.add_argument('--save',action='store_true',help='save every visual track for offline video review')
    p.add_argument('--check',action='store_true',help='audit shared frame times without loading models')
    p.add_argument('--actors',choices=AIRFRAMES,nargs='+',default=AIRFRAMES)
    p.add_argument('--phases',choices=PASSES,nargs='+',default=PASSES)
    p.add_argument('--weights',type=Path)
    p.add_argument('--segment',type=Path)
    p.add_argument('--outline',type=Path)
    p.add_argument('--pair',nargs=2,type=Path,metavar=('MASK','HEAD'))
    p.add_argument('--history',type=float,default=1.2)
    p.add_argument('--recheck',action='store_true')
    p.add_argument('--confirmations',type=int,default=0)
    p.add_argument('--clutter-check',action='store_true')
    p.add_argument('--startup-margin',action='store_true')
    p.add_argument('--retain',action='store_true')
    p.add_argument('--sustain',action='store_true')
    motion_option(p)
    publication_options(p)
    p.add_argument('--hz',type=int,default=10)
    p.add_argument('--skew-ms',type=float,default=40.)
    p.add_argument('--sweep',choices=SWEEPS,default='timed')
    p.add_argument('--clock',choices=['grid','measured'],default='grid')
    p.add_argument('--crop-mode',choices=CROP_MODES,default='native')
    p.add_argument('--backend',choices=['cpu','opencv','coreml'],default='cpu')
    a = p.parse_args()
    try:
        validate_release(a)
    except ValueError as error:
        p.error(str(error))
    if (a.anchor_mode or a.outline_sampling) and (a.edge<=1280 or not a.normalize or a.sweep!='rank'):
        p.error('native sensor crops require a larger sensor and --normalize --sweep rank')
    if a.outline_sampling and not a.pair:
        p.error('sensor outline sampling requires a paired model')
    if a.reference_sweep and (a.normalize or a.sweep!='rank'):
        p.error('reference sweep requires rank mode without normalization')
    if not 1<=a.hz<=60 or not 0<a.skew_ms<500/a.hz:
        p.error('invalid identifier or grid settings')
    if a.check:
        for actor in a.actors:
            for phase in a.phases:
                _,g,_,observed,n = prepare(actor,phase,a.take,a.hz,a.skew_ms/1000,a.stepped,a.edge)
                print(actor,phase,'pass' if quality(g,n,a.hz) else 'reject',
                      len(g),'of',n,'max gap',round(float(np.diff(g).max(initial=0)),3),
                      'spread ms',round(float(np.ptp(observed,axis=0).max())*1000,3))
        return
    if not a.name or not a.name.isidentifier() or not all((a.weights,a.segment,a.outline)):
        p.error('scoring requires a name, detector, segmenter and outline model')
    folder = ROOT/a.name
    cv2.setNumThreads(1)
    net = Network(a.weights,backend=a.backend)
    settings = {k:dict(file=v.name,sha256=sha256(v.read_bytes()).hexdigest()) if isinstance(v,Path)
                else v for k,v in vars(a).items() if k not in RELEASE_SETTINGS}
    settings.update(release_settings(a))
    for key in ('motion_scale','anchor_mode','outline_sampling'):
        if settings[key] is None:
            settings.pop(key)
    if a.pair:
        settings['pair'] = [dict(file=v.name,sha256=sha256(v.read_bytes()).hexdigest()) for v in a.pair]
    folder.mkdir(parents=True,exist_ok=False)
    (folder/'params.json').write_text(json.dumps(settings,indent=2),encoding='utf8')
    rows,frames = [],[]
    for actor in dict.fromkeys(a.actors):
        for phase in dict.fromkeys(a.phases):
            new,samples = group(actor,phase,net,a)
            rows.extend(new)
            frames.extend(samples)
            print(actor,phase,[(r['coat'],r['correct'],r['visible'],r['switches']) for r in new],flush=True)
    table(folder/'ticks.csv',frames)
    table(folder/'stability.csv',audit_ticks(frames))
    table(folder/'matched.csv',rows)


if __name__=='__main__':
    main()
