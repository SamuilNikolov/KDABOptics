"""Model position jitter along motion separately when estimating a released optical change."""
import numpy as np

from . import noise_fit as previous

METHODS = ('linked','aligned_average','cross','marginal','projected','persistent','guard')
JITTER = .05
LENGTH = previous.LENGTH


def models(t,p,step,cov):
    span = t[:,[-1]]-t[:,[0]]
    x = (t-t[:,[0]])/span-.5
    design = np.stack([np.ones_like(x),x,x*x,step],axis=2)
    tr = design.swapaxes(1,2)
    y = p-p[:,[0]]
    speed = np.linalg.solve(tr@design,tr@y)[:,1]/span
    size = np.linalg.norm(speed,axis=1)
    unit = speed/np.maximum(size[:,None],1.e-8)
    unit[size<5.] = [1.,0.,0.]
    q = np.linalg.qr(design,mode='complete')[0][:,:,4:]
    qt = q.swapaxes(1,2)
    z = qt@y
    along = np.einsum('bnc,bc->bn',z,unit)
    reduced = qt[:,None]@cov@q[:,None]
    residual = np.broadcast_to(z[:,None],(*reduced.shape[:3],3))
    white = np.linalg.solve(reduced,residual)
    determinant = np.linalg.slogdet(reduced)[1]
    baseline = np.sum(white*residual,axis=(2,3))+3.*determinant
    projected = np.einsum('bmnc,bc->bmn',white,unit)
    cross = baseline-determinant-np.sum(projected*along[:,None],axis=2)
    variance = np.where(size<5.,0.,(JITTER*size)**2)
    enlarged = reduced+variance[:,None,None,None]*np.eye(LENGTH-4)
    a = np.broadcast_to(along[:,None,:,None],(*enlarged.shape[:3],1))
    other = cross+np.linalg.slogdet(enlarged)[1]+np.sum(a*np.linalg.solve(enlarged,a),axis=(2,3))
    def normalize(scores):
        z = np.exp(-.5*(scores-scores.min(axis=1,keepdims=True)))
        return z/z.sum(axis=1,keepdims=True)
    cross_prob = normalize(np.where((size<5.)[:,None],baseline,cross))
    combined = normalize(np.concatenate([baseline,other],axis=1))
    yes,no = np.split(combined,2,axis=1)[::-1]
    # If the direction is unavailable the hypotheses coincide. Keep the original model.
    no = np.where((size<5.)[:,None],no+yes,no)
    yes = np.where((size<5.)[:,None],0.,yes)
    return speed,cross_prob,no,yes


def estimate(stamps,rays,points,exposure):
    t,u,p = previous.onset_refit.validate(stamps,rays,points)
    old,split,_ = previous.estimate(t,u,p,exposure)
    step = (t>=split[:,None]).astype(float)
    c,_ = previous.distribution(t,p,step)
    speed,cross,no,yes = models(t,p,step,c)
    aligned = previous.align(t,u,exposure)
    y = previous.projected(aligned,p)
    uv = previous.projected(aligned,np.broadcast_to(speed[:,None],p.shape))[:,8:10].mean(axis=1)
    mag = np.linalg.norm(uv,axis=1)
    direction = uv/np.maximum(mag[:,None],1.e-8)
    direction[mag<1.e-8] = [1.,0.]
    distance = np.linalg.norm(p,axis=2)
    white = (distance*np.radians(.02))**2
    c += 4.+(np.eye(LENGTH)*white[:,:,None])[:,None]
    shift = (JITTER*mag)**2
    diag = np.eye(LENGTH)*shift[:,None,None,None]
    z = distance*np.radians(.05)
    smooth = (.94**(abs(t[:,:,None]-t[:,None,:])/.2)*z[:,None,:]*z[:,:,None])[:,None]
    def compute(matrix):
        a = np.broadcast_to(step[:,None,:,None],(*matrix.shape[:3],1))
        w = np.linalg.solve(matrix,a)[...,0]
        w /= np.sum(w*step[:,None],axis=2,keepdims=True)
        return w@y
    def adjust(matrix,v):
        along = np.einsum('bmk,bk->bm',compute(matrix+diag)-v,direction)
        return v+along[:,:,None]*direction[:,None,:]
    def mean(prob,v):
        return np.einsum('bm,bmk->bk',prob,v)
    base = compute(c)
    augmented = compute(c+smooth)
    steady = mean(no,base)
    ratio = yes.sum(axis=1,keepdims=True)
    guard = ratio*old['linked']+(1.-ratio)*old['aligned_average']
    result = dict(linked=old['linked'],aligned_average=old['aligned_average'],cross=mean(cross,base),
                  marginal=mean(no+yes,base),projected=steady+mean(yes,adjust(c,base)),
                  persistent=steady+mean(yes,adjust(c+smooth,augmented)),guard=guard)
    if not np.isfinite(np.stack(list(result.values()))).all():
        raise ValueError('invalid motion estimate')
    return result,split,ratio[:,0]
