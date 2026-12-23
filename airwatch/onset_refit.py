"""First-alert step estimates from linked bearings and relative position reports."""
import numpy as np

from .block_contrast import project
from .dose_grid import norm

LENGTH = 18
SPLITS = np.arange(LENGTH-11,LENGTH-1)
RHO = .7
CLOCK = .25


def validate(stamps,rays,points):
    t,u,p = (np.asarray(v,float) for v in (stamps,rays,points))
    if (t.ndim!=2 or not 1<=len(t)<=256 or t.shape[1]!=LENGTH
            or p.shape!=u.shape or p.shape!=(*t.shape,3)
            or not all(np.isfinite(v).all() for v in (t,u,p))
            or np.any(np.abs(np.diff(t,axis=1)-.2)>.1000001)
            or np.any(abs(norm(u)-1.)>1.e-6) or np.any(np.sum(p*u,axis=2)<=0.)
            or np.any(norm(u[:,:,:2])<1.e-5)):
        raise ValueError('expected contiguous 5 Hz linked windows with well-defined azimuth')
    return t,u,p


def bank(t,y,design,rho):
    """Residualize the step bank against a common whitened nuisance model."""
    phi = rho**(np.diff(t,axis=1)/.2)
    sd = np.sqrt(1.-phi*phi)
    def whiten(a):
        b = a.copy()
        b[:,1:] = (a[:,1:]-phi[:,:,None]*a[:,:-1])/sd[:,:,None]
        return b
    grid = (np.arange(LENGTH)[:,None]>=SPLITS).astype(float)
    steps = whiten(np.broadcast_to(grid,(*t.shape,len(SPLITS))))
    a = whiten(design)
    b = whiten(y-y[:,[0]])
    tr = a.swapaxes(1,2)
    solve = np.linalg.solve(tr@a,tr)
    step_coef,base = solve@steps,solve@b
    contrast = steps-a@step_coef
    length = np.sqrt(np.sum(contrast**2,axis=1))
    standardized = (contrast.swapaxes(1,2)@b)/length[:,:,None]
    best = np.argmax(norm(standardized),axis=1)
    def select(choice):
        ids = np.arange(len(choice))
        denom = length[ids,choice]
        value = standardized[ids,choice]/denom[:,None]
        beta = base-step_coef[ids,:,choice,None]*value[:,None,:]
        error = b-a@beta-steps[ids,:,choice,None]*value[:,None,:]
        dof = (LENGTH-design.shape[2]-1)*y.shape[2]
        scatter = np.sqrt((error*error).sum(axis=(1,2))/dof)
        return value,np.maximum(1.,scatter)/denom,beta
    return best,select


def envelope(value,scale,when,velocity):
    nearest = norm(project(value,velocity,CLOCK))
    high = np.maximum(norm(value+velocity*CLOCK),norm(value-velocity*CLOCK))
    return dict(value=value,scale=scale,when=when,velocity=velocity,nearest=nearest,
                width=np.maximum(0.,high-nearest))


def estimate(stamps,rays,points):
    """Rows are independent windows, ending on the selected decision packet.

    All points use one local ENU origin at the optical center. A caller
    resets history after any gap, association break or change of camera.
    """
    t,u,p = validate(stamps,rays,points)
    span = t[:,[-1]]-t[:,[0]]
    z = (t-t[:,[-1]])/span
    design = np.stack((np.ones_like(z),z,z*z),axis=2)
    horizontal = np.cross(u,[0.,0.,1.])
    horizontal /= norm(horizontal)[:,:,None]
    axes = np.stack((horizontal,np.cross(horizontal,u)),axis=2)
    residuals = np.einsum('bnjk,bnk->bnj',axes,p)
    ids = np.arange(len(t))
    chosen,report = bank(t,p,design,RHO)
    optical,fit = bank(t,residuals,design[:,:,:1],RHO)
    _,mean = bank(t,residuals,design[:,:,:1],0.)
    def velocity(beta,index):
        return (beta[:,1]+2.*beta[:,2]*z[ids,index,None])/span
    step,scale,beta = report(chosen)
    index = SPLITS[chosen]
    result = dict(enu=envelope(step,scale,t[ids,index],velocity(beta,index)))
    tr = design.swapaxes(1,2)
    curve = np.linalg.solve(tr@design,tr@(u-u[:,[0]]))
    distance = norm(p).mean(axis=1)
    for name,selector,choice in (('means',mean,chosen),('linked',fit,chosen),('optical',fit,optical)):
        step,scale,_ = selector(choice)
        index = SPLITS[choice]
        apparent = np.einsum('bij,bj->bi',axes[ids,index],velocity(curve,index))
        result[name] = envelope(step,scale,t[ids,index],apparent*distance[:,None])
    return result
