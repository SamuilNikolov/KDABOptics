"""Calibration error on fixed optical anchors at paired native sensor resolutions."""
import argparse
from collections import defaultdict

import numpy as np

from .decision_timeline import rows
from .geometry import unit
from .material_trials import COATS,setup,verify
from .recordings import Recording,evaluation_labels,read
from .score import table
from .sensor_delta import camera,config,measure,validate_clock
from .track_audit import hull
from .weather_data import ROOT


CASES = [('reference',0)]+[(kind,sign*amount) for kind,amounts in
         [('cx_px',(1,3,5)),('cy_px',(1,3,5)),('focal_pct',(.5,1,2)),
          ('pitch_deg',(.02,.05,.1)),('roll_deg',(.25,.5,1))]
         for amount in amounts for sign in (-1,1)]
PAIRS = [('DA42','landing','HDLand811'),('DA62','landing','HDLand811'),
         ('DA62','departure','FullHDStep811')]


def rays(anchors,lens,kind,offset):
    """Reinterpret the same pixels with a single calibration error, in camera-local axes."""
    pixels = np.asarray(anchors,float)
    if (pixels.ndim!=2 or pixels.shape[1]!=2 or not np.isfinite(pixels).all()
            or not np.isfinite(offset) or lens.model!=1 or not np.isfinite(lens.f) or lens.f<=0
            or not np.allclose(lens.R@lens.R.T,np.eye(3),atol=1e-6,rtol=0)
            or not np.isclose(np.linalg.det(lens.R),-1,atol=1e-6,rtol=0)):
        raise ValueError('invalid pinhole calibration or image points')
    x,y = (pixels-lens.center).T
    f = lens.f
    basis = lens.R
    if kind=='cx_px':
        x = x-offset
    elif kind=='cy_px':
        y = y-offset
    elif kind=='focal_pct':
        f *= 1+offset/100
        if f<=0:
            raise ValueError('invalid focal length')
    elif kind in ('pitch_deg','roll_deg'):
        u,v = np.cos(np.radians(offset)),np.sin(np.radians(offset))
        # Positive pitch lifts forward. Positive roll lowers camera right.
        transform = ([[u,0,v],[0,1,0],[-v,0,u]] if kind=='pitch_deg' else
                     [[1,0,0],[0,u,-v],[0,v,u]])
        basis = transform@basis
    elif kind!='reference' or offset!=0:
        raise ValueError('unknown perturbation')
    return unit(np.column_stack((np.full(len(x),f),x,-y))@basis)


def angle(a,b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),(a*b).sum(axis=1)))


def load(folder,actor,phase,coat,edge):
    spec,width,norm,search = config(folder,actor,phase)
    if width!=edge or norm or search:
        raise ValueError('expected native sensing and inference')
    rec = Recording(verify(setup(actor,phase,coat,spec['take'],True,width)))
    validate_clock(rec.scene,rec.serials)
    if rec.lenses[0].w!=width or rec.fps!=30:
        raise ValueError('unexpected camera format')
    truth = evaluation_labels(rec,hull=hull(actor))
    ticks = [r for r in rows(folder,'ticks.csv') if
             (r['actor'],r['phase'],r['coat'])==(actor,phase,coat)]
    frames = read(folder/f'{actor}_{phase}_{coat}.json')
    tracks = []
    errors,decisions = measure(rec,frames,ticks,truth,matched_tracks=tracks)
    points = np.full((540,2),np.nan)
    source = np.full((540,3),np.nan)
    for i,key in enumerate(tracks):
        if key is not None:
            obs, = [o for o in frames[i]['observations'] if o['track']==key]
            if not np.allclose(obs['eye_enu'],rec.lenses[0].eye,rtol=0,atol=1e-5):
                raise ValueError('camera position changed')
            points[i] = obs['anchor_px']
            source[i] = obs['ray_enu']
    return dict(rec=rec,spec=spec,points=points,source=source,errors=errors,
                truth=unit(truth['state'][:,:3]-rec.lenses[0].eye),
                answers=np.array([v for _,_,v in decisions]))


def fixed_support(pair):
    a,b = pair
    if (a['spec']!=b['spec'] or not np.array_equal(a['rec'].scene,b['rec'].scene)
            or not np.allclose(camera(a['rec']),camera(b['rec']),atol=1e-6,rtol=0)
            or not np.allclose(a['truth'],b['truth'],atol=1e-8,rtol=0)):
        raise ValueError('different model, camera or scene')
    matched = np.isfinite(a['errors']) & np.isfinite(b['errors'])
    if not matched.any():
        raise ValueError('no common matches')
    return matched


def transitions(actor,labels720,labels1080):
    a,b = np.asarray(labels720),np.asarray(labels1080)
    if a.ndim!=1 or not a.size or a.shape!=b.shape:
        raise ValueError('unmatched answers')
    bad_a,bad_b = (a!='') & (a!=actor),(b!='') & (b!=actor)
    return dict(paired=len(a),both_correct=int(((a==actor)&(b==actor)).sum()),
                gained_correct=int(((a!=actor)&(b==actor)).sum()),
                lost_correct=int(((a==actor)&(b!=actor)).sum()),
                both_wrong=int((bad_a&bad_b).sum()),new_wrong=int((~bad_a&bad_b).sum()),
                removed_wrong=int((bad_a&~bad_b).sum()),both_withheld=int(((a=='')&(b=='')).sum()))


def compare(actor,phase,coat,high,clips,failures):
    pair = [load(ROOT/f,actor,phase,coat,w) for f,w in [('TrafficStep811',1280),(high,1920)]]
    mask = fixed_support(pair)
    who = dict(actor=actor,phase=phase,coat=coat)
    clips.append(dict(**who,**transitions(actor,*(d['answers'][mask] for d in pair))))
    for i in np.flatnonzero(mask):
        a,b = (d['answers'][i] for d in pair)
        if any(v and v!=actor for v in (a,b)):
            failures.append(dict(**who,frame=int(i),scene_s=pair[0]['rec'].scene[i],
                                 label720=a,label1080=b))
    for data in pair:
        lens = data['rec'].lenses[0]
        anchors = data['points'][mask]
        actual = data['truth'][mask]
        original = rays(anchors,lens,'reference',0)
        baseline = angle(original,actual)
        if (not np.allclose(original,data['source'][mask],rtol=0,atol=1e-7)
                or not np.allclose(baseline,data['errors'][mask],rtol=0,atol=2.e-6)):
            raise ValueError('saved pixels and bearings disagree')
        labels = data['answers'][mask]
        for key,v in CASES:
            changed = rays(anchors,lens,key,v)
            yield (lens.w,key,v),(angle(changed,actual),angle(changed,original),baseline,
                                  labels==actor,labels=='',int(np.isnan(data['errors']).sum()))


def summarize(pool):
    for (actor,phase,width,key,value),group in sorted(pool.items()):
        errors,shifts,ref,correct,abstain = (np.concatenate(part) for part in list(zip(*group))[:5])
        n = len(errors)
        if not n or not np.isfinite([errors,shifts,ref]).all():
            raise ValueError('invalid bearing set')
        pct = lambda x,q:round(float(np.percentile(x,q)),6)
        yield dict(actor=actor,phase=phase,width=width,parameter=key,offset=value,
                   exposures=len(group)*540,missed_this_sensor=sum(x[-1] for x in group),
                   paired=n,correct=int(correct.sum()),wrong=int((~correct & ~abstain).sum()),
                   abstained=int(abstain.sum()),error_deg50=pct(errors,50),error_deg95=pct(errors,95),
                   ray_shift_deg95=pct(shifts,95),paired_change_deg50=pct(errors-ref,50),
                   over_005deg=int((errors>.05).sum()))


def study():
    pool = defaultdict(list)
    clips,failures = [],[]
    for actor,phase,high in PAIRS:
        for coat in COATS:
            for k,v in compare(actor,phase,coat,high,clips,failures):
                for scope in ((actor,phase),('pooled','pooled')):
                    pool[(*scope,*k)].append(v)
        print('Verified',actor,phase,flush=True)
    return list(summarize(pool)),clips,failures


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    a = p.parse_args()
    folder = ROOT/a.name
    if not a.name.isidentifier() or folder.exists():
        p.error('use a fresh report name')
    result,clips,failures = study()
    folder.mkdir()
    table(folder/'residuals.csv',result)
    table(folder/'clips.csv',clips)
    if failures:
        table(folder/'failures.csv',failures)
    print(len(result),'rows')
