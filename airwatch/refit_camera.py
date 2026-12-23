"""Reconstruct first image alerts on the Block891 frames and measure chronological refits."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import block_camera as camera,local_replay,refit_trials as refit
from .block_camera_report import score
from .check_block_camera import METRICS,verify
from .recordings import read
from .refit_stream import History
from .reserve_protocol import PROJECT,identifier,digest
from .step_replay import verified_clip

POLICY = 'robust45'
CASES = camera.CASES[3:]


def design(source,archive):
    verify()
    plan,tasks = camera.design(source)
    manifest = read(METRICS/'block_891'/'manifest.json')
    if manifest['plan']!=plan or plan!=read(archive/'plan.json'):
        raise ValueError('image data changed')
    refs = {identifier(k):r for k,r in local_replay.collect(archive,tasks,camera.validate)}
    if identifier([identifier([s,refs[identifier(s)]]) for s in tasks])!=manifest['rows']:
        raise ValueError('different observations')
    code = dict(plan['code'])
    for name in ('onset_refit','refit_stream','refit_camera','refit_trials','block_camera_report'):
        path = 'airwatch/'+name+'.py'
        code[path] = digest(PROJECT/path)
    return dict(experiment='refit896',split='development',code=code,policy=POLICY,clips=plan['clips'],
                tasks=plan['tasks'],references=manifest['rows'],cases=list(CASES),
                methods=list(refit.METHODS),fields=list(refit.FIELDS)),tasks,refs


def chronological(packets):
    history = History()
    for i,(p,_,obs) in enumerate(packets):
        active = POLICY in obs.get('methods',{})
        result = history.push(p,active)
        if active:
            return i,result
    raise ValueError('missing original indication')


def evaluate(clip,state,seed,case,reference):
    feed,delta = camera.prior.reports(state,case,(-1)**seed)
    records = list(camera.observe(clip['optical'],feed))
    i,out = chronological(records)
    # Only now compare to the stored alert and access withheld targets.
    original = camera.audit(clip,state,case,delta,records)
    if original!=reference or original['methods'][POLICY]['early']:
        raise ValueError('first alert changed')
    if out['status']!='measured':
        return dict(status=out['status'])
    elapsed,t,location,delay = state[:4]
    j = int(np.searchsorted(elapsed,camera.ONSET))
    if i<j or records[i][0].stamp!=t[i]:
        raise ValueError('wrong alignment')
    spatial = delta[i].copy()
    if case=='mixed':
        spatial -= delay[i]-location[i]
    transverse = camera.prior.camera.reference(state,delta,case)[i]
    if np.linalg.norm(transverse)<1.e-7:
        transverse[:] = 0.
    scores = dict(status='measured')
    for key in refit.METHODS[1:]:
        row = out[key]
        v = row['report_enu_m' if key=='enu' else 'optical_right_up_m']
        fit = dict(value=np.array([v]),velocity=np.array([row['velocity_mps']]),
                   when=np.array([row['split_s']]),scale=np.array([row['uncalibrated_scale_m']]),
                   nearest=np.array([row['minimum_timing_only_m']]),width=np.array([row['width_timing_only_m']]))
        result = refit.errors(fit,(spatial if key=='enu' else transverse)[None],t[j])
        scores[key] = {k:round(float(x[0]),7) for k,x in result.items()}
    return scores


def block(fleet,clip,spec,refs):
    state = camera.measurements(fleet,clip,spec)
    result = {}
    for c in CASES:
        r = refs[c]['methods'][POLICY]['first']
        checked = score(refs,c,POLICY)['checked']
        row = dict(state='silent' if not r else 'unchecked' if not checked else 'checked')
        if checked:
            row.update(original=r,fit=evaluate(clip,state,spec['seed'],c,refs[c]))
        result[c] = row
    return result


def validate(spec,rows):
    if set(rows)!=set(CASES):
        raise ValueError('incomplete camera comparison')
    for r in rows.values():
        if r['state'] in ('silent','unchecked'):
            if len(r)!=1:
                raise ValueError('unsupported measurements')
            continue
        if r['state']!='checked' or r['original']['quality']!='verified':
            raise ValueError('invalid attribution')
        fit = r['fit']
        if fit['status'] in ('invalid_geometry','insufficient_history'):
            if len(fit)!=1:
                raise ValueError('partial measurement')
            continue
        if fit['status']!='measured' or set(fit)!={'status',*refit.METHODS[1:]}:
            raise ValueError('invalid first window')
        for k in refit.METHODS[1:]:
            a = fit[k]
            if (set(a)!=set(refit.FIELDS) or not np.isfinite(list(a.values())).all()
                    or not 0<=a['time_error']<=a['error']+1.e-6 or a['scale']<=0.
                    or not 0<=a['up_min']<=a['nearest']+1.e-6 or a['width']<0.
                    or a['aligned'] not in (0.,1.) or a['up_aligned'] not in (0.,1.)
                    or abs(np.hypot(a['up_error'],a['planar_error'])-a['error'])>1.e-5):
                raise ValueError('invalid change estimate')


def run(source,archive,folder,until):
    plan,tasks,refs = design(source,archive)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:block(
        fleet,verified_clip(source,s['clip']),s,refs[identifier(s)]),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('archive',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.archive,a.folder,a.until)
