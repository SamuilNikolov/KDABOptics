"""Generate causal 1 Hz hypotheses and score first alarms on paired recorded scenes."""
from dataclasses import replace
from math import hypot
from statistics import median
import numpy as np

from .epoch_bias import BiasMonitor
from .epoch_shift import candidate
from .freshness import Fix,triple
from .freshness_trials import SharedCamera,normalize,score,signature,timeline

# For each scenario all methods see identical noise, clocks, losses and candidates.
PROFILES = ('ordinary','hidden','drift','recovery','age_only','coarse','speed','rough',
            'partial','tagged','random_age','gap')
SHIFTS = (0,25,-25,50,-50)
FEATURES = ('z','estimate','sigma','speed','edge','ramp','scatter','advantage','npre',
            'npost','span','speed_change','age_step','image','optical_change','sight_fraction',
            'pre_image_sd','post_image_sd','image_count','nominal_age','transport','gap')
RULES = ('step','bias','joint','guard','guard_image','strict','weak','contrast')


def histories(scene,seed,name):
    pos,eye,frames,_,_,_,schedule,t,noise,timing,spike,drop,repeat,vnoise = scene
    rng = np.random.default_rng(int(signature(['latency936',seed,name])[:16],16))
    idx = schedule[1]
    stamp = t[idx]
    start = float(frames[0]['t']+rng.uniform(5.,8.5))
    active = stamp>=start
    phase = rng.uniform(-.055,.055)
    jitter = rng.normal(0.,.085,len(idx))
    for i in range(1,len(idx)):
        jitter[i] = .15*jitter[i-1]+np.sqrt(1.-.15**2)*jitter[i]
    change = rng.uniform(.16,.64)
    base = rng.uniform(.03,.16,len(idx))
    random_age = rng.uniform(.02,.7,len(idx))
    network = np.minimum(4.,.35*np.exp(.6*timing[idx])+.8*(spike[idx]<.10))
    tags = rng.random(len(idx))
    asynchronous = rng.uniform(.05,.4,len(idx))
    for p in PROFILES:
        hidden = change*active
        if p=='drift':
            hidden = change*np.clip((stamp-start)/rng.uniform(2.,6.),0.,1.)
        if p=='recovery':
            hidden = change*(~active)
        true_age = base+hidden
        stated = base.copy()
        if p in ('ordinary','speed','rough','coarse'):
            stated = true_age
        elif p=='partial':
            stated = base+hidden*.5
        elif p=='random_age':
            true_age = random_age
        elif p=='age_only':
            # Delay affects position but velocity has its own clock.
            pass
        loss = drop[idx]<.15
        if p=='gap':
            loss |= active & (stamp-start<2.)
        resolution = .5 if p=='coarse' else .1
        stamp_age = np.round(stated/resolution)*resolution
        if p=='tagged':
            # Separate receiver update time for 85% of fixes. Abstain on unmatched reports.
            stamp_age = np.round(true_age/.02)*.02
            loss |= tags<.15
        epoch = np.minimum(stamp,np.round(stamp-stamp_age,6))
        actual = stamp-true_age-phase-jitter
        vt = stamp-base-phase-jitter-asynchronous if p=='age_only' else actual
        point = pos(actual)
        speed = (pos(vt+.05)-pos(vt-.05))/.1
        axis = normalize(speed if p!='age_only' else (pos(actual+.05)-pos(actual-.05))/.1)
        if p=='speed':
            speed += active[:,None]*axis*4.
        mult = 2. if p=='rough' else 1.
        point += mult*noise[idx]
        speed += mult*vnoise[idx]
        packets = {}
        for j,i in enumerate(idx):
            if loss[j]:
                continue
            f = Fix(float(epoch[j]),float(stamp[j]+network[j]),triple(point[j]),.6,triple(speed[j]))
            states = {s:triple(point[j]+s*axis[j]*active[j]) for s in SHIFTS}
            packets[i] = f,states
        yield p,start,float(change),packets,repeat<.12


def spread(x):
    return median(abs(u-median(x)) for u in x) if x else None


def features(agent,row,ages):
    m = row['change']
    b = m['before']
    fixes,links,residuals = zip(*agent.buffer)
    speed = [hypot(*f.speed) for f in fixes]
    age = [ages[f.t] for f in fixes]
    post = [v for v in residuals[b:] if v is not None]
    pre = [v for v in residuals[:b] if v is not None]
    # Only compare optical positions through a continuous link.
    if links[-1] is None or any(x!=links[-1] for x in links[b-2:]):
        pre,post = [],[]
    else:
        pre = [v for v,l in zip(residuals[:b],links[:b]) if v is not None and l==links[-1]]
    delta = median(post)-median(pre) if post and len(pre)>=2 else None
    # Projection of velocity onto the image from the reported geometry.
    proj = None
    if links[-1]:
        eye = links[-1][0][2]
        r = [x-y for x,y in zip(fixes[-1].point,eye)]
        if hypot(*r)>0:
            cos = sum(x*y for x,y in zip(fixes[-1].speed,r))/(speed[-1]*hypot(*r))
            proj = max(0.,1.-cos*cos)**.5
    v = [m['z'],m['estimate_m'],m['sigma_m'],m['speed_mps'],m['boundary_m'],m['ramp_z'],
         m['scatter'],m.get('advantage'),b,m['after'],fixes[-1].t-fixes[0].t,
         median(speed[b:])-median(speed[:b]),median(age[b:])-median(age[:b]),
         m['image_component_m'],delta,proj,spread(pre),spread(post),len(post),
         age[-1],fixes[-1].arrival-fixes[-1].t-age[-1],fixes[b].t-fixes[b-1].t]
    return [round(float(x),5) if x is not None else None for x in v]


def simulate(scene,start,packets,repeats):
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    agents = {s:BiasMonitor() for s in SHIFTS}
    rows = {s:[] for s in SHIFTS}
    ages = {fix.t:float(scene[7][i]-fix.t) for i,(fix,_) in packets.items()}
    for now,i in timeline(scene,packets,repeats,1):
        if now>scene[2][0]['t']+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        f,points = packets[i]
        for s,agent in agents.items():
            r = agent.push(replace(f,point=points[s]),camera,now)
            m = r['change']
            if not m or abs(m['z'])<2.5:
                continue
            v = features(agent,r,ages)
            contrast = (r['bias_checked'] and v[14] is not None and
                        v[14]*(1 if m['estimate_m']>0 else -1)>2. and m['image_component_m'] is not None)
            flags = (r['abrupt_step'],r['bias_checked'],r['image_checked'],r['guarded'],
                     r['guarded'] and r['image_checked'],candidate(m,5.1),candidate(m,3.6),contrast)
            mask = sum((1<<j) for j,hit in enumerate(flags) if hit)
            # Association labels and onset are strictly scoring fields.
            status = 'absent'
            if m['image_component_m'] is not None:
                event = dict(r,t=scene[2][0]['t']+7.,alert=True)
                status = score(scene,[event],'clean',0)['identity']
            rows[s].append([round(now-start,6),int(scene[7][i]<start),status,mask,v])
    return rows
