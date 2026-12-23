"""One paired replay of historical support and a conditional measurement without a lock."""
import numpy as np

from . import gate_camera,historical_trials,sight_trial
from .evidence_pass import project
from .local_replay import verify
from .native_pair import name
from .recordings import Recording,STORE,read
from .reserve_protocol import identifier
from .sight_envelope import Monitor

CLIP = 'WX_Heavy_departure_DA42'
SPEC = dict(clip=CLIP,seed=1,profile='nominal')
CASE = 'side25'


def streams(root):
    source = root/'Cadence836'
    native = read(root/'NativePair811/plan.json')['sources'][name('DA42','departure','stock',1280)]
    rec = Recording(STORE/native['path'])
    clip = gate_camera.verified_clip(source,CLIP)
    frames = clip['optical']
    clock = {}
    for i,t in enumerate(rec.scene):
        clock.setdefault(float(t),i)
    frame_ids = [clock[f['t']] for f in frames]
    if (rec.fps!=30 or rec.windows[0]!=(0,0,1280,720) or len(frame_ids)!=480
            or frame_ids[0]!=0 or any(b<=a for a,b in zip(frame_ids,frame_ids[1:]))
            or not np.allclose(rec.lenses[0].eye,clip['eye'],rtol=0,atol=.001)):
        raise ValueError('different source observations')
    fleet = gate_camera.Fleet()
    state = gate_camera.measurements(fleet,clip,SPEC)
    feed,delta = gate_camera.base.prior.reports(state,CASE,-1)
    # Only the already archived Robust 4.5 response and Linked estimate enter this film.
    history = list(gate_camera.historical_pair.observe(frames,feed))
    feed,_ = gate_camera.base.prior.reports(state,CASE,-1)
    original = list(gate_camera.base.observe(frames,feed))
    if len(history)!=80 or len(original)!=80:
        raise ValueError('missing optical alignment')
    onset = gate_camera.base.ONSET
    check = Monitor('synchronized')
    observations = []
    for i,((link,measured,alert,fit),(p,_,conventional)) in enumerate(zip(history,original,strict=True)):
        q = link.packet
        if p.stamp!=q.stamp or p.available!=q.available or p.available!=frames[p.frame]['t']:
            raise ValueError('different measurement clocks')
        active = state[0][i]>=onset
        interval = check.push(p.stamp,p.available,p.point,frames[p.frame]['observations']) if active else None
        value = None
        if alert and fit['status']=='measured':
            value = fit['linked']['optical_right_up_m']
        observations.append(dict(frame=frame_ids[p.frame],t=p.available-frames[0]['t'],
            stamp=p.stamp-frames[0]['t'],xy=project(rec,p.point),
            track=q.observation['track'] if q.observation else None,
            support=link.support,age=link.age,measured=measured,ordinary='robust45' in conventional.get('methods',{}),
            historical=alert is not None,vector=value,interval=interval))
    audit = historical_trials.audit(clip,state,delta,CASE,history)
    prior = gate_camera.base.audit(clip,state,CASE,delta,original)
    sight = sight_trial.evaluate(fleet,clip,SPEC)
    return rec,dict(zip(frame_ids,frames)),observations,audit,prior,sight


def receipt(root,folder,schedule,validate):
    plan = read(root/folder/'plan.json')
    if plan['tasks']!=identifier(schedule):
        raise ValueError('changed task schedule')
    key = dict(plan=identifier(plan),spec=SPEC)
    saved = read(root/folder/'jobs'/f'{schedule.index(SPEC):05d}.json')
    return verify(saved,key,validate)


def verified(root):
    rec,frames,trace,a,b,s = streams(root)
    source = root/'Cadence836'
    _,tasks = gate_camera.base.design(source)
    earlier = receipt(root,'Block891',tasks,gate_camera.base.validate)
    old = receipt(root,'Historical900',[j for j in tasks if j['profile'] in historical_trials.PROFILES],
                  historical_trials.validate)
    _,jobs = sight_trial.design(source)
    sight = receipt(root,'Sight906',jobs,sight_trial.validate)
    first = next(x for x in trace if x['historical'])
    bounded = next(x for x in trace if x['interval'] and x['interval']['positive_triple'])
    limit = sight['synchronized'][CASE]['first']
    if (s!=sight or b!=earlier[CASE] or a!=old[CASE] or a['early'] or a['first']['quality']!='verified'
            or not a['first']['provisional'] or old['noisy']['first'] or old['noisy']['early']
            or any(x['ordinary'] for x in trace) or first['support']!='competing'
            or abs(first['t']-7.-a['first']['time'])>1.e-6 or not limit['valid']
            or abs(bounded['t']-7.-limit['time'])>1.e-6
            or not np.allclose(bounded['interval']['transverse_m'],[limit['low'],limit['high']])):
        raise ValueError('displayed evidence differs from archives')
    return rec,frames,trace
