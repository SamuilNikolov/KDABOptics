"""Paired, fixed-window replay against cached KDAB optical rays at 1 Hz."""
import argparse
import csv
from pathlib import Path
import numpy as np

from sitegeo import runways
from . import alignment_run as source
from .strip_motion import strip, estimate, compare, closure

PROFILES = ('center','age','lateral','drift','slow','pointing','gaps','short_gap','age_drift')
METHODS = ('tangent','raw','clock','angle','coverage','guard','closure')
SIGNS = (0,40,-40)
QUERIES = np.arange(15,146)/10.
STAMPS = np.array([2,3,4,5,6,10,11,12,13,14],float)
DRAWS = 256


def setup():
    return [strip(origin[:2],axis[:2]) for origin,axis,length in runways.values()]


def unit(x):
    return x/np.linalg.norm(x,axis=-1,keepdims=True)


def track(scene,profile,sign):
    """Controlled replay. Change the bearing by the known physical shift.

    This preserves the original angular error to first order. There is
    no new render or occlusion model. No truth is sent to estimate().
    """
    pos,eye,frames,labels,actor = scene[:5]
    t,rays,ident = source.primary(frames,labels,actor)
    ts = t+frames[0]['t']
    p = pos(ts)
    direction = unit((pos(ts+.05)-pos(ts-.05))[:,:2]).mean(0)
    right = np.array([direction[1],-direction[0],0.])
    def moved(q):
        dt = q-frames[0]['t']
        step = np.zeros_like(dt)
        if profile=='lateral':
            step = np.full_like(dt,3.)
        if profile in ('drift','age_drift'):
            step = 5.*np.clip((dt-6.5)/3.,0.,1.)
        if profile=='slow':
            step = 5.*(dt-8.)/14.
        return pos(q)+sign*step[:,None]*right
    if profile in ('lateral','drift','age_drift','slow'):
        rays = unit(rays+unit(moved(ts)-eye)-unit(p-eye))
    if profile=='pointing':
        angle = np.deg2rad(sign*.08)*np.clip((t-6.5)/3.,0.,1.)
        x,y,z = rays.T
        rays = unit(np.stack((x-y*angle,y+x*angle,z+angle),axis=1))
    if profile in ('gaps','short_gap'):
        duration = .55 if profile=='gaps' else .25
        keep = (abs(t-4.25)>duration)&(abs(t-11.75)>duration)
        t,rays,ident = t[keep],rays[keep],ident[keep]
    return moved,t,rays,ident


def camera(scene,profile,sign):
    eye,frames = scene[1:3]
    pos,t,rays,ident = track(scene,profile,sign)
    motion = estimate(t,rays,eye,setup(),QUERIES)
    if motion is None or not motion.valid.any():
        raise RuntimeError('no unique plane in this planned study view')
    key = motion.strip
    # A failed association does not remove a prediction from the scores.
    bad = np.array([not ident[a:b].all() for a,b in motion.spans])
    observed = unit(np.stack([np.interp(QUERIES,t,r) for r in rays.T],axis=1))
    nearest = np.minimum(abs(QUERIES-t[np.maximum(0,np.searchsorted(t,QUERIES)-1)]),
                         abs(QUERIES-t[np.minimum(len(t)-1,np.searchsorted(t,QUERIES))]))
    # Keep the single-ray comparator off gaps too.
    u = np.searchsorted(t,QUERIES).clip(1,len(t)-1)
    supported = (t[u]-t[u-1]<=.25)&(nearest<=.10)&(t[u-1]<=QUERIES)&(t[u]>=QUERIES)
    q = frames[0]['t']+QUERIES
    truth = pos(q)
    station = (truth[:,:2]-key.origin)@key.axis
    speed = ((pos(q+.05)-pos(q-.05))[:,:2]@key.axis)/.10
    keep = motion.valid
    score = closure(motion)
    errors = dict(frames=len(QUERIES),available=int(keep.sum()),wrong=int((keep&bad).sum()),
                  closure_m=round(score,4) if score is not None else None,
                  median_sine=round(float(np.median(motion.sine[keep])),4))
    for title,delta in [('station_m',motion.station-station),
                        ('velocity_mps',motion.speed-speed),('up_m',motion.up-truth[:,2])]:
        errors['mae_'+title],errors['p95_'+title] = np.round(
            [abs(delta[keep]).mean(),np.percentile(abs(delta[keep]),95)],4)
    return pos,motion,bad,observed,supported,~(ident[u]&ident[u-1]),errors


def randomize(name,partition):
    seed = 31002000 if partition=='evaluation' else 31001000
    rng = np.random.default_rng(int(source.base.signature(['strip',name,seed])[:16],16))
    shape=(DRAWS,len(STAMPS))
    t = STAMPS+rng.uniform(-.008,.008,shape)
    offset = rng.uniform(-.5,.5,(DRAWS,1))
    query = np.rint((t+offset-QUERIES[0])*10).astype(int).clip(0,len(QUERIES)-1)
    keep = rng.random(shape)>=.15
    age = rng.uniform(.15,.80,(DRAWS,1))
    noise = rng.normal(size=(*shape,3))*3.
    for j in range(1,len(STAMPS)):
        rho = .9**((t[:,j]-t[:,j-1])/.2)[:,None]
        noise[:,j] = rho*noise[:,j-1]+np.sqrt(1-rho*rho)*noise[:,j]
    return t,query,keep,age,noise,rng.normal(size=(*shape,3))*.45


def evaluate(scene,profile,record,draw):
    eye,frames = scene[1:3]
    pos,motion,bad,observed,supported,bad_ray,_ = record
    t,q,keep,age,noise,vnoise = draw
    delayed = age*(t>=8.) if profile in ('age','age_drift') else 0.
    actual = (frames[0]['t']+t-delayed).ravel()
    point = pos(actual).reshape(noise.shape)+noise
    velocity = ((pos(actual+.05)-pos(actual-.05))/.10).reshape(noise.shape)+vnoise
    axis = motion.strip.axis
    speed = motion.speed[q]
    valid = keep & motion.valid[q] & (speed>=8.)
    ray = observed[q]
    u = unit(velocity)
    tangent = u-ray*(u*ray).sum(-1,keepdims=True)
    power = np.sum(tangent*tangent,axis=-1)
    eligible = keep & supported[q] & (power>=.0064)
    station = (point[...,:2]-motion.strip.origin)@axis
    score = closure(motion)
    stable = score is not None and score<=15.
    # Guard only uses velocity from available late reports. The guard
    # threshold is never consulted if the clock fit abstains.
    speed_mask = valid & (t>=8.)
    mean_speed = np.sum(np.where(speed_mask,velocity[...,:2]@axis,0.),axis=1) / np.maximum(
        speed_mask.sum(axis=1),1)
    for shift in SIGNS:
        move = shift*(t>=8.)
        residual = station+move-motion.station[q]
        raw,clock = compare(residual,speed,t,valid)
        adjusted_point = point-eye
        adjusted_point[...,:2] += move[...,None]*axis
        along = np.sum(adjusted_point*tangent,axis=-1)/np.maximum(1.e-8,power)
        tangent_est = compare(along,np.linalg.norm(velocity,axis=-1),t,eligible)[0]
        angle = valid & (motion.sine[q]>=.14)
        coverage = valid & (motion.support[q]>=.85)
        for method,result,mask in [
            ('tangent',tangent_est,eligible),('raw',raw,valid),('clock',clock,valid),
            ('angle',compare(residual,speed,t,angle)[1],angle),
            ('coverage',compare(residual,speed,t,coverage)[1],coverage),
            ('guard',clock,valid),('closure',np.where(stable,clock,np.nan),valid)]:
            # Account for optical identity on every contributing observation.
            if method in ('raw','tangent'):
                mask = mask & (t>=8.)
            wrong = np.any(mask & (bad_ray if method=='tangent' else bad)[q],axis=1)
            if method=='closure' and bad[motion.valid].any():
                wrong[:] = True
            used = np.isfinite(result)
            # Prior late-age bound is directional. It can only explain lag.
            threshold = np.where(result<0,20.+.8*mean_speed,20.) if method=='guard' else 20.
            flag = used & (abs(result)>=threshold)
            signed = flag & (result*shift>0.)
            error = abs(result-shift)
            yield dict(shift_m=shift,method=method,trials=len(t),scored=int(used.sum()),
                       alerts=int(flag.sum()),wrong_track=int((wrong&used).sum()),
                       signed=int(signed.sum()),verified=int((signed&~wrong).sum()),
                       verified_10m=int((signed&~wrong&(error<=10.)).sum()),
                       total_error_m=round(float(error[used].sum()),4))


def run(cache,destination,partition):
    if partition not in ('development','evaluation'):
        raise ValueError('choose development or evaluation')
    names=sorted(source.base.clips('train')) if partition=='development' else source.base.VIEWS
    fleet = source.base.Fleet()
    rows,errors = [],[]
    for name in names:
        scene = source.base.draw(name,31000013,cache,fleet)
        draw = randomize(name,partition)
        for profile in PROFILES:
            for side in ((-1,1) if profile in ('lateral','drift','age_drift','pointing','slow') else (0,)):
                key = dict(partition=partition,view=name,profile=profile,side=side)
                rec = camera(scene,profile,side)
                errors.append(dict(**key,**rec[-1]))
                rows.extend(dict(**key,**v) for v in evaluate(scene,profile,rec,draw))
    destination.mkdir(parents=True,exist_ok=True)
    for suffix,values in [('camera',errors),('comparison',rows)]:
        path = destination/f'{partition}_{suffix}.csv'
        with path.open('w',newline='',encoding='utf8') as f:
            writer=csv.DictWriter(f,fieldnames=list(values[0]))
            writer.writeheader()
            writer.writerows(values)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('partition',choices=('development','evaluation'))
    args=parser.parse_args()
    run(args.cache,args.output,args.partition)
