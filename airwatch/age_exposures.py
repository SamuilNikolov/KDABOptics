"""Causal replay of delivered camera bearings for an already associated split."""
import numpy as np

from .age_profile import basis,inputs,least_squares

MODES = ('velocity','sparse','dense','spline','spline_dense')
ADDITIONAL = ('spline_sparse','dense_reduced','sparse_boost','by_sign')


class Exposures:
    """Index delivered optical data only. Keys reconstruct a link and never
    enter an estimator. Raw frames, identity labels and simulated positions
    are not needed to fit either trajectory.
    """
    def __init__(self,frames):
        self.frames = {}
        for arrival,frame in frames:
            t = frame['t']
            if t in self.frames or not t<=arrival<=t+6.:
                raise ValueError('ambiguous exposure or invalid delivery')
            rays = {}
            for obs in frame['observations']:
                key = obs['track'],frame.get('epoch'),tuple(obs['eye_enu'])
                ray = np.asarray(obs['ray_enu'],float)
                if (key in rays or ray.shape!=(3,) or not np.isfinite(ray).all()
                        or abs(np.linalg.norm(ray)-1.)>1.e-5):
                    raise ValueError('invalid bearing')
                rays[key] = ray
            self.frames[t] = arrival,rays
        self.times = sorted(self.frames)

    def linked(self,update,audit):
        end = update['available_s']
        eye = tuple(audit['eye'])
        linked = []
        key = None
        n = update['n']
        for fix,view in zip(audit['fixes'][:n],audit['views'][:n],strict=True):
            if view is None:
                continue
            stamp,transverse,strength = view
            frame = self.frames.get(stamp)
            if frame is None or frame[0]>end:
                return None
            v = np.asarray(fix[2],float)
            axis = v/np.linalg.norm(v)
            # Reproduce the original projected axis. Reject ambiguous matches
            # rather than choosing by a name or distance to the simulated actor.
            expected = np.asarray(transverse)*strength
            matches = [k for k,b in frame[1].items() if k[2]==eye and
                       np.linalg.norm(axis-(axis@b)*b-expected)<1.e-7]
            if len(matches)!=1 or (key is not None and matches[0]!=key):
                return None
            key = matches[0]
            linked.append(stamp)
        if len(linked)<4:
            return None
        # Always preserve the sparse samples. Additional samples are limited
        # to roughly five per second between the first and last linked ones.
        dense = []
        for t in self.times:
            if linked[0]<=t<=linked[-1] and self.frames[t][0]<=end and key in self.frames[t][1]:
                if t in linked or not dense or t-dense[-1]>=.19:
                    dense.append(t)
        def bearings(times):
            return np.array(times),np.stack([self.frames[t][1][key] for t in times])
        return bearings(linked),bearings(dense)


def sample_weight(times):
    support = np.diff(np.r_[times[0]-.2,.5*(times[1:]+times[:-1]),times[-1]+.2])
    return np.minimum(1.,support/.2)


def camera_rows(series,epoch,knots,distance):
    times,rays = series
    _,op = basis(times-epoch,knots)
    # Orthogonal projection enforces both angular coordinates. Use the
    # same optical precision at both densities but reduce the influence
    # of nearly coincident samples with local time quadrature.
    weight = np.sqrt(sample_weight(times))/np.hypot(.65,.0004*distance)
    projection = np.eye(3)-rays[:,:,None]*rays[:,None,:]
    return (weight[:,None,None,None]*projection[:,:,None,:]*
            np.column_stack((np.ones(len(op)),op))[:,None,:,None]).reshape(len(times)*3,-1)


def fit(t,k,v,anchor,lag,epoch,knots,series,weight=1.):
    # Reference point is a weak scale prior, the same under both hypotheses.
    # 100 m allows for the hypothesized position change on either side.
    rows = [np.pad(np.eye(3)/100.,((0,0),(0,3*(2+len(knots)))))]
    y = [anchor/100.]
    if series is not None:
        rows.append(camera_rows(series,epoch,knots,np.linalg.norm(anchor))*np.sqrt(weight))
        y.append(np.zeros(len(rows[-1])))
    prior = np.repeat([0.,0.,1./4.]+[1./1.2]*len(knots),3)
    target = np.concatenate([*y,v.ravel()/.55])
    def cost(shift):
        op,_ = basis(t-shift,knots)
        design = np.pad(np.kron(op,np.eye(3))/.55,((0,0),(3,0)))
        return least_squares(np.vstack([*rows,design]),target,prior)
    age = np.where(np.arange(len(t))<k,max(-lag,0.),max(lag,0.))
    return cost(age)-cost(0.)


def evaluate(first,update,audit,camera,extended=False):
    t,k,v,axis,anchor,_,_,lag = inputs(first,update,audit)
    linked = camera.linked(update,audit)
    if linked is None:
        return None
    sparse,dense = linked
    epoch = audit['fixes'][k-1][0]
    knots = np.arange(-10.,12.,2.)
    knots = knots[(knots>t.min()+.5)&(knots<t.max()-.5)]
    empty = np.array([])
    def margin(part,series,weight=1.):
        return fit(t,k,v,anchor,lag,epoch,part,series,weight)
    scores = dict(velocity=margin(empty,None),sparse=margin(empty,sparse),
                  dense=margin(empty,dense),spline=margin(knots,None),
                  spline_dense=margin(knots,dense))
    if extended:
        # Match total scalar camera precision. This does not make the
        # temporal distribution or the angular information identical.
        ratio = sample_weight(dense[0]).sum()/sample_weight(sparse[0]).sum()
        scores.update(spline_sparse=margin(knots,sparse),
                      dense_reduced=margin(knots,dense,1./ratio),
                      sparse_boost=margin(knots,sparse,ratio),
                      by_sign=scores['spline_dense' if first['estimate']>0. else 'sparse'])
    if not np.isfinite(list(scores.values())).all():
        raise ValueError('invalid score')
    return dict(scores=scores,sparse=len(sparse[0]),dense=len(dense[0]))
