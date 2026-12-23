"""Causal release of short changes with independent current-residual and step-size requirements."""
import numpy as np

from .adaptive_contrast import predict
from .angle_floor import decisions
from .block_contrast import N,project
from .dose_grid import norm
from .joint_change import SPLIT
from .onset_refit import CLOCK,LENGTH,estimate

BRANCHES = ('strict5','cautious14')
LIMITS = (12,15,18,21)
# Minimum fitted step after timing allowance, minimum recent residual, timing adjustment on recent.
RULES = dict(refit=(0,0,False))
for change in LIMITS:
    RULES['step'+str(change)] = (change,0,False)
for corrected,prefix in ((False,'raw'),(True,'timed')):
    for current in LIMITS:
        RULES[prefix+str(current)] = (0,current,corrected)
    for change,current in ((12,12),(15,12),(15,15)):
        RULES[prefix+str(change)+'x'+str(current)] = (change,current,corrected)
BASELINES = ('angle60',*BRANCHES)
METHODS = (*BASELINES,*(b+'_'+k for b in BRANCHES for k in RULES))


def evidence(t,rays,points):
    """Refit only on actual jump or peak candidates, never on a supplied onset."""
    obs,levels = decisions(t,rays,points)
    b,_,flags = predict(t,rays,points)
    level = levels['angle60']['level']
    origin = obs['origin']['joint5']
    jump = origin>=0
    short = jump|flags['strict5']|flags['cautious14']
    supported = short & (np.arange(len(t))>=LENGTH-1)
    i,j = np.nonzero(supported)
    change,raw,timed = (np.zeros(level.shape) for _ in range(3))
    refit = np.zeros_like(obs['center'])
    for left in range(0,len(i),256):
        q,r = i[left:left+256],j[left:left+256]
        idx = r[:,None]+np.arange(1-LENGTH,1)
        p = points[q[:,None],idx]
        u = rays[idx]
        fit = estimate(t[idx],u,p)['linked']
        h = np.cross(u[:,-3:],[0.,0.,1.])
        h /= norm(h)[:,:,None]
        recent = np.stack([np.sum(p[:,-3:]*a,axis=2).mean(axis=1)
                           for a in (h,np.cross(h,u[:,-3:]))],axis=1)
        refit[q,r] = fit['value']
        change[q,r] = fit['nearest']
        raw[q,r] = norm(recent)
        timed[q,r] = norm(project(recent,fit['velocity'],CLOCK))
    original = obs['center'].copy()
    i,j = np.nonzero(short&~jump&~level)
    original[i,j] = b['delta'][i,j-N]
    i,j = np.nonzero(jump)
    original[i,j] = obs['changes']['optical'][i,origin[i,j]-SPLIT]
    return dict(valid=obs['valid'],level=level,jump=jump,flags={m:flags[m] for m in BRANCHES},
                original=original,center=obs['center'],refit=refit,supported=supported,
                change=change,raw=raw,timed=timed)


def release(obs,method):
    """1 = jump, 2 = sustained level, 3 = block. A rejected jump never erases the level."""
    branch,_,rule = method.partition('_')
    jump,level = obs['jump'],obs['level']
    peak = obs['flags'][branch] if branch!='angle60' else np.zeros_like(jump)
    if rule:
        step,current,adjust = RULES[rule]
        allow = obs['supported']&(obs['change']>=step)&(obs['timed' if adjust else 'raw']>=current)
        jump,peak = jump&allow,peak&allow
    return np.where(jump,1,np.where(level,2,np.where(peak,3,0))).astype(np.int8)


def first(obs,method,onset):
    """Use the evaluation boundary only to score prehistory and the first subsequent response."""
    code = release(obs,method)
    active = code>0
    if np.any(active[:,:onset]!=active[:1,:onset]):
        raise ValueError('different pre-change evidence')
    hit = active[:,onset:].any(axis=1)
    j = onset+active[:,onset:].argmax(axis=1)
    key = np.arange(len(j)),j
    src = code[key]
    if method in BASELINES:
        value = obs['original'][key]
    else:
        value = np.where((src==2)[:,None],obs['center'][key],obs['refit'][key])
    return bool(active[0,:onset].any()),hit,j,src,value
