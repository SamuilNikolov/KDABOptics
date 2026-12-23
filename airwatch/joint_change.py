"""Two kinds of evidence on an uninterrupted optical link at five reports per second.

The level test allows slow six-metre errors. A separate transient test
requires a report discontinuity and optical disagreement. Neither is an
identity test. Arrays contain observed quantities only.
"""
import numpy as np

from .dose_grid import compare, norm

# Each jump lasts at most through the tenth report after its fitted onset.
WINDOW, SPLIT, KEEP = 9, 6, 8
FLOOR = (6.,.975,4.75)
# Minimum guarded report change, minimum optical change, two-vote level.
CHANNELS = dict(change5=(5.,4.,None), change4=(4.,3.,None),
                joint5=(5.,4.,'nominal'), joint4=(4.,3.,'nominal'),
                joint_soft=(4.,3.,'soft'), joint3=(3.,3.,'peak'))
POLICIES = ('peak','floor',*CHANNELS)


def windows(x):
    return np.lib.stride_tricks.sliding_window_view(x,WINDOW,axis=1).swapaxes(-1,2)


def fit(t,rays,points):
    """Evaluate the same nine-point GLS contrast as step_evidence.estimate.

    Assumes dose_grid.compare already checked the arrays and cadence. Use
    local coordinates relative to one fixed optical center. No look-ahead
    at a neighboring score or knowledge of the intervention time.
    """
    s = np.lib.stride_tricks.sliding_window_view(t,WINDOW)
    span = s[:,-1]-s[:,0]
    x = (s-s[:,SPLIT,None])/span[:,None]
    b = np.broadcast_to(np.arange(WINDOW)>=SPLIT,s.shape)
    design = np.stack([x*x,x,np.ones_like(x),b],axis=-1)
    cov = 9.*.9**(abs(s[:,:,None]-s[:,None,:])/.2)+.25**2*np.eye(WINDOW)
    chol = np.linalg.cholesky(cov)
    white = np.linalg.solve(chol,design)
    tr = white.swapaxes(1,2)
    inverse = np.linalg.solve(tr@white,tr)
    sigma = norm(inverse[:,-1,:])
    weights = np.linalg.solve(chol.swapaxes(1,2),inverse[:,3:,:].swapaxes(1,2))[:,:,0]
    p = windows(points)
    a = np.linalg.solve(chol,p-p[:,:,:1])
    coeff = inverse@a
    scatter = np.sqrt(np.sum((a-white@coeff)**2,axis=(2,3))/(3*(WINDOW-4)))
    jump = coeff[:,:,3]
    velocity = coeff[:,:,1]/span[:,None]
    speed2 = np.sum(velocity**2,axis=-1)
    dt = np.sum(velocity*jump,axis=-1)/np.where(speed2>1.e-6,speed2,1.)
    dt = np.where(speed2>1.e-6,np.clip(dt,-.25,.25),0.)
    guarded = norm(jump-velocity*dt[...,None])/(sigma*np.maximum(1.,scatter))

    ray = rays/norm(rays)[:,None]
    right = np.cross(ray,[0.,0.,1.])
    right /= norm(right)[:,None]
    basis = np.stack([right,np.cross(right,ray)],axis=1)
    y = np.einsum('ijk,qik->qij',basis,points)
    optical = np.einsum('ij,qijk->qik',weights,windows(y))
    projected = np.einsum('ijk,qik->qij',basis[SPLIT:len(s)+SPLIT],jump)
    agreement = norm(optical-projected)<=np.maximum(3.*sigma,.35*norm(jump))
    noise = np.sqrt(sigma**2+np.radians(.02)**2*np.sum((weights*windows(norm(points)))**2,axis=2))
    return dict(guarded=guarded,optical=optical,strength=norm(optical)/noise,
                agreement=agreement,enu=jump,scatter=scatter)


def slow_radius(t,obs):
    """Separate the assumed report covariance from the measured optical terms."""
    sigma,rho,multiplier = FLOOR
    extra = np.empty(len(t))
    for j,left in enumerate(obs['start']):
        q = t[left:j+1]
        dt = abs(q[:,None]-q)/.2
        extra[j] = np.mean(sigma**2*rho**dt-9.*.9**dt)
    return np.maximum(obs['rules']['peak']['radius'],multiplier*np.sqrt(obs['scale']**2+extra))


def run(t,rays,points):
    """All outputs at index j are available on receipt of exposure j."""
    t,rays,points = (np.asarray(v,float) for v in (t,rays,points))
    obs = compare(t,rays,points)
    floor = slow_radius(t,obs)
    obs['slow_radius'] = floor
    vote = (obs['nearest']>floor)&obs['valid']
    active = vote.copy()
    active[:,0] = False
    active[:,1:] &= vote[:,:-1]
    rules = obs['rules']
    result = dict(peak=rules['peak']['active'],floor=active)
    result.update({k:active.copy() for k in CHANNELS})
    obs['origin'] = {k:np.full(active.shape,-1,dtype=int) for k in POLICIES}
    if len(t)<WINDOW:
        return obs,result

    event = fit(t,rays,points)
    obs['changes'] = event
    # A transient can explain an early response, never a new one many
    # seconds later. A removal opposite to an old level must not confirm it.
    offset = WINDOW-1
    factor = rules['peak']['radius'][:,offset:]/(4.*obs['scale'][:,offset:])
    # Scatter and Peak can both reflect the same error. Use the larger
    # inflation once. The original guarded score already includes scatter.
    scale = np.maximum(1.,factor/np.maximum(1.,event['scatter']))
    strength = np.where(event['agreement'],event['guarded']/scale,0.)
    soft = (obs['nearest']>2.5*obs['scale']) & obs['valid']
    soft[:,1:] = soft[:,1:] & soft[:,:-1]
    soft[:,0] = False
    levels = dict(soft=soft,nominal=rules['nominal']['active'],peak=rules['peak']['active'])
    good = {k:(strength>=a)&(event['strength']>=b) for k,(a,b,_) in CHANNELS.items()}
    for lag in range(min(KEEP,len(t)-offset)):
        j = offset+lag
        end = len(t)-j
        center = obs['center'][:,j:]
        change = event['optical'][:,:end]
        same = np.sum(center*change,axis=-1)>.7*norm(center)*norm(change)
        for k,(_,_,level) in CHANNELS.items():
            if level is None:
                if lag:
                    continue
                selected = good[k]
            else:
                selected = same & good[k][:,:end] & levels[level][:,j:]
            # If several changes fit, keep the latest eligible one.
            origin = obs['origin'][k][:,j:]
            use = selected & (origin<0)
            origin[:] = np.where(use,np.arange(end)+SPLIT,origin)
            result[k][:,j:] |= selected
    return obs,result
