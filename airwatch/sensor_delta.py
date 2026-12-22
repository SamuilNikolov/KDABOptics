"""Compare saved high-resolution Diamond trials on identical camera rays and scene ticks."""
import argparse
import numpy as np

from .decision_timeline import rows,timeline
from .geometry import unit
from .material_trials import AIRFRAMES,PASSES,COATS,verify,setup
from .recordings import read,Recording,evaluation_labels
from .score import table
from .weather_data import ROOT


def config(folder,actor,phase):
    p = read(folder/'params.json')
    if (not p['stepped'] or not p['save'] or p['clock']!='grid' or p['hz']!=30
            or actor not in p['actors'] or phase not in p['phases']):
        raise ValueError('expected a saved 30 Hz stepped replay')
    signature = {k:v for k,v in p.items() if k not in
                 ('name','edge','normalize','actors','phases')}
    edge = p.get('edge',1280)
    if edge!=1280 and not signature.get('reference_gates',False):
        raise ValueError('use --reference-gates to preserve angular decision thresholds')
    signature.pop('reference_gates',None)
    signature.setdefault('startup_margin',False)
    signature.setdefault('retain',False)
    signature.setdefault('sustain',False)
    norm = p.get('normalize',False)
    sweep = signature.pop('reference_sweep',False)
    if sweep and (norm or p['sweep']!='rank'):
        raise ValueError('invalid reference sweep')
    return signature,edge,norm,sweep


def camera(rec):
    lens = rec.lenses[0]
    spec = lens.spec
    if (lens.w*9!=lens.h*16 or spec['projection']!=1 or spec['k']!=[0]*4
            or not np.allclose(spec['principal_px'],[(lens.w-1)/2,(lens.h-1)/2],atol=1e-6,rtol=0)):
        raise ValueError('expected a centered rectilinear runway camera')
    return np.r_[lens.eye,lens.R.ravel(),spec['fov'],spec['fit'],lens.f/lens.w]


def validate_clock(scene,serials):
    if (len(scene)!=540 or len(serials)!=540 or len(set(serials))!=540
            or not np.isfinite(scene).all()
            or not np.allclose(scene-scene[0],np.arange(540)/30,rtol=0,atol=1.1e-8)):
        raise ValueError('incomplete, held or irregular capture')


def measure(rec,predictions,ticks,truth,*,matched_tracks=None):
    if len(predictions)!=540 or len(ticks)!=540 or not truth['visible'].all():
        raise ValueError('expected all 540 visible exposures')
    angles = np.full(540,np.nan)
    decisions = []
    rays = unit(truth['state'][:,:3]-rec.lenses[0].eye)
    for i,(p,r) in enumerate(zip(predictions,ticks)):
        if (i!=int(r['frame']) or i!=p['frame'] or float(r['tick'])!=p['t']
                or float(r['scene_s'])!=rec.scene[i] or not np.isfinite(p['t'])
                or abs(p['t']-rec.scene[i])>1.1e-8):
            raise ValueError('frame clock mismatch')
        obs = p['observations']
        distances = [np.linalg.norm(o['center_px']-truth['center'][i])/truth['size'][i,0] for o in obs]
        found = bool(distances and min(distances)<.25)
        label = ''
        if found:
            o = obs[int(np.argmin(distances))]
            label = o['visual_model'] or ''
            ray = np.asarray(o['ray_enu'])
            if ray.shape!=(3,) or not np.isclose(np.linalg.norm(ray),1,atol=1.e-6):
                raise ValueError('invalid visual ray')
            angles[i] = np.degrees(np.arccos(np.clip(rays[i]@unit(ray),-1,1)))
        if str(found)!=r['found'] or label!=r['prediction']:
            raise ValueError('saved track and scored decision disagree')
        if matched_tracks is not None:
            matched_tracks.append(o['track'] if found else None)
        decisions.append((i,p['t'],label))
    return angles,decisions


def angle_stats(series):
    data = np.asarray(series)
    if data.ndim!=2 or np.isinf(data).any():
        raise ValueError('expected rows of angles or missed detections')
    common = np.isfinite(data).all(axis=0)
    for row in data:
        summary = {}
        for name,mask in [('found',np.isfinite(row)),('paired',common)]:
            summary[name] = int(mask.sum())
            for q in (50,95):
                summary[f'{name}_deg{q}'] = round(float(np.percentile(row[mask],q)),6) if mask.any() else None
        yield summary


def pooled(groups):
    """Pool exposure errors, never average per-finish percentiles."""
    if len(groups)!=len(COATS):
        raise ValueError('expected every finish')
    errors = np.concatenate([g[1] for g in groups],axis=1)
    for j,angles in enumerate(angle_stats(errors)):
        records = [g[0][j] for g in groups]
        if [r['coat'] for r in records]!=list(COATS) or len({r['run'] for r in records})!=1:
            raise ValueError('incomplete or reordered sensor runs')
        totals = {key:sum(r[key] for r in records) for key in
                  ('correct','wrong','missed','abstained','over_30hz_budget','timed_frames')}
        if totals['timed_frames']!=errors.shape[1] or totals['missed']+angles['found']!=errors.shape[1]:
            raise ValueError('timed and measured counts disagree')
        yield dict(run=records[0]['run'],actor=records[0]['actor'],phase=records[0]['phase'],
                   **totals,**angles,min_capture_fps=min(r['capture_fps'] for r in records),
                   worst_infer_ms95=max(float(r['infer_ms95']) for r in records))


def compare(folders,actor,phase,*,groups=None):
    configs = [config(f,actor,phase) for f in folders]
    sig = configs[0][0]
    paths = [c[1:] for c in configs]
    if (any(c[0]!=sig for c in configs) or paths[0]!=(1280,False,False)
            or len(paths)<2 or len(set(paths))!=len(paths)):
        raise ValueError('use matched models and distinct sensor modes starting at 1280')
    def select(folder,name):
        return [r for r in rows(folder,name) if r['actor']==actor and r['phase']==phase]
    ticks = [select(f,'ticks.csv') for f in folders]
    timing = [select(f,'matched.csv') for f in folders]
    captures = {}
    for coat in COATS:
        reference = None
        summaries,angles = [],[]
        for f,(_,edge,norm,sweep),samples,stats in zip(folders,configs,ticks,timing):
            key = edge,coat
            if key not in captures:
                rec = Recording(verify(setup(actor,phase,coat,sig['take'],True,edge)))
                validate_clock(rec.scene,rec.serials)
                if rec.fps!=30 or rec.lenses[0].w!=edge:
                    raise ValueError('unexpected film format')
                captures[key] = rec,evaluation_labels(rec)
            rec,truth = captures[key]
            if reference is None:
                reference = rec
            if (not np.array_equal(rec.scene,reference.scene)
                    or not np.allclose(camera(rec),camera(reference),atol=1.e-6,rtol=0)):
                raise ValueError('different exposure times or camera calibration')
            selected = [s for s in samples if s['coat']==coat]
            predictions = read(f/f'{actor}_{phase}_{coat}.json')
            errors,decisions = measure(rec,predictions,selected,truth)
            angles.append(errors)
            d = timeline(decisions,actor)
            missed = int(np.isnan(errors).sum())
            t, = [s for s in stats if s['coat']==coat]
            if (int(t['timed_frames'])!=540 or int(t['found'])!=540-missed
                    or int(t['answered'])!=540-d['unanswered'] or int(t['correct'])!=d['correct']
                    or int(t['take'])!=sig['take'] or any(int(s['take'])!=sig['take'] for s in selected)):
                raise ValueError('timing and track totals differ')
            capture = read(rec.path/'trial.json')['stats']
            summaries.append(dict(run=f.name,actor=actor,phase=phase,coat=coat,edge=edge,normalize=norm,
                                  reference_sweep=sweep,
                                  first_eye_only=capture.get('first_eye_only',False),
                                  correct=d['correct'],wrong=d['wrong'],missed=missed,
                                  abstained=d['unanswered']-missed,first_sustained_ms=d['first_sustained_ms'],
                                  capture_fps=round(capture['delivery_fps'],3),
                                  capture_age95_ms=round(capture['p95_age_ms'],3),
                                  infer_ms95=t['ms95'],over_30hz_budget=int(t['over_30hz_budget']),
                                  timed_frames=int(t['timed_frames'])))
        if groups is not None:
            groups.append((summaries,angles))
        for summary,angular in zip(summaries,angle_stats(angles)):
            yield {**summary,**angular}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    p.add_argument('--actor',choices=AIRFRAMES,default='DA62')
    p.add_argument('--phase',choices=PASSES,default='departure')
    a = p.parse_args()
    if not all(s.isidentifier() for s in [a.name,*a.runs]):
        p.error('use local experiment identifiers')
    groups = []
    result = list(compare([ROOT/r for r in a.runs],a.actor,a.phase,groups=groups))
    totals = list(pooled(groups))
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'sensor.csv',result)
    table(folder/'pooled.csv',totals)
    for run in a.runs:
        print(run,{k:sum(r[k] for r in result if r['run']==run) for k in
                   ['correct','wrong','missed','abstained','over_30hz_budget']})


if __name__=='__main__':
    main()
