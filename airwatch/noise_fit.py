"""Estimate a released step under a distribution of position error correlations."""
import numpy as np

from . import onset_refit,step_precision

# Nominal sigma, subsequent sigma, serial correlation, independent reset at split.
MODELS = ((3.,3.,.4,False),(3.,3.,.9,False),(6.,6.,.65,False),
          (6.,6.,.9,False),(6.,6.,.975,False),(3.,6.,.9,False),
          (3.,6.,.9,True),(6.,6.,.9,True))
METHODS = ('linked','mixture','equal','best','average','pooled','aligned_equal','aligned_average')
LENGTH = onset_refit.LENGTH


def distribution(t,p,step):
    """Restricted Gaussian likelihood after removing a free quadratic plus step."""
    x = (t-t[:,[-1]])/(t[:,[-1]]-t[:,[0]])
    design = np.stack([np.ones_like(x),x,x*x,step],axis=-1)
    values = p-p[:,[0]]
    lag = abs(t[:,:,None]-t[:,None,:])/.2
    scores,matrices = [],[]
    for before,after,rho,reset in MODELS:
        sd = before+(after-before)*step
        c = rho**lag*sd[:,None,:]*sd[:,:,None]
        if reset:
            c *= step[:,None,:]==step[:,:,None]
        matrices.append(c)
        # Whiten standardized readings with the first-order innovations.
        # The first sample of an independent replacement is marginal again.
        phi = rho**(np.diff(t,axis=1)/.2)
        if reset:
            phi *= np.diff(step,axis=1)==0.
        scale = np.sqrt(1.-phi**2)
        def whiten(a):
            y = a/sd[...,None]
            y[:,1:] = (y[:,1:]-phi[...,None]*y[:,:-1])/scale[...,None]
            return y
        a,b = whiten(design),whiten(values)
        tr = a.swapaxes(1,2)
        gram = tr@a
        y = b-a@np.linalg.solve(gram,tr@b)
        sign,logdet = np.linalg.slogdet(gram)
        if np.any(sign<=0):
            raise ValueError('singular trajectory fit')
        logc = 2.*(np.log(sd).sum(axis=1)+np.log(scale).sum(axis=1))
        scores.append(np.sum(y*y,axis=(1,2))+3.*(logc+logdet))
    score = np.stack(scores,axis=1)
    prob = np.exp(-.5*(score-score.min(axis=1,keepdims=True)))
    return np.stack(matrices,axis=1),prob/prob.sum(axis=1,keepdims=True)


def align(t,u,exposure):
    f = np.asarray(exposure,float)
    if (f.shape!=t.shape or not np.isfinite(f).all() or np.any((f<t)|(f-t>.065))
            or np.any(np.diff(f,axis=1)<=0)):
        raise ValueError('invalid exposure alignment')
    fraction = ((f[:,1:]-t[:,1:])/np.diff(f,axis=1))[...,None]
    out = u.copy()
    out[:,1:] -= fraction*np.diff(u,axis=1)
    length = np.linalg.norm(out,axis=-1,keepdims=True)
    if np.any(length<1.e-6):
        raise ValueError('ambiguous interpolated ray')
    return out/length


def projected(u,p):
    right = np.cross(u,[0.,0.,1.])
    length = np.linalg.norm(right,axis=-1,keepdims=True)
    if np.any(length<1.e-5):
        raise ValueError('undefined optical up')
    right /= length
    return np.einsum('bnjk,bnk->bnj',np.stack([right,np.cross(right,u)],axis=2),p)


def estimate(stamps,rays,points,exposure):
    t,u,p = onset_refit.validate(stamps,rays,points)
    old,split = step_precision.estimate(t,u,p)
    step = (t>=split[:,None]).astype(float)
    c,prob = distribution(t,p,step)
    optical = np.linalg.norm(p,axis=2)*np.radians(.02)
    c += 4.+(np.eye(LENGTH)*optical[:,:,None]**2)[:,None]
    equal = c.mean(axis=1)
    pooled = np.einsum('bi,bijk->bjk',prob,c)
    def weights(matrix):
        z = np.linalg.solve(matrix,step[...,None])[...,0]
        return z/(step*z).sum(axis=1,keepdims=True)
    w = np.stack([weights(a) for a in c.swapaxes(0,1)],axis=1)
    average = np.einsum('bi,bij->bj',prob,w)
    uniform = weights(equal)
    best = w[np.arange(len(t)),np.argmax(prob,axis=1)]
    y = projected(u,p)
    corrected = projected(align(t,u,exposure),p)
    def apply(z,v=y):
        return np.einsum('bn,bnk->bk',z,v)
    result = dict(linked=old['linked'],mixture=old['mixture'],equal=apply(uniform),
                  best=apply(best),average=apply(average),pooled=apply(weights(pooled)),
                  aligned_equal=apply(uniform,corrected),aligned_average=apply(average,corrected))
    if not np.isfinite(np.stack(list(result.values()))).all():
        raise ValueError('nonfinite step')
    return result,split,prob
