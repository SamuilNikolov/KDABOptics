"""Causal fragment abstention on locked stereo observations, without type or truth."""
from itertools import permutations

import numpy as np

from .live_pair import HZ, px


def features(lenses,matches):
    """Triangulate individual observations. No temporal smoothing or labels."""
    a,b=lenses
    slots=np.array([row[0] for row in matches])
    xy=np.array([[eye['anchor_px'] for eye in row[1:]] for row in matches],float)
    widths=np.array([[eye['width_px'] for eye in row[1:]] for row in matches],float)
    if (not len(slots) or (np.diff(slots)<=0).any() or not np.isfinite(xy).all()
            or not np.isfinite(widths).all() or widths.min()<=0.):
        raise ValueError('invalid stereo samples')
    u=a.rays(xy[:,0])[0]
    v=b.rays(xy[:,1])[0]
    xyz=px.pair.intersect(a.eye,u,b.eye,v).midpoint
    size=np.stack([np.linalg.norm(xyz-eye.eye,axis=1)*widths[:,i]/eye.f
                   for i,eye in enumerate(lenses)],axis=1)
    return slots,xy,widths,xyz,size


def compare(small,large,last):
    """Return first suspicious decision for each policy, never before both locks."""
    (start,(s,x,w,p,size)),(other,(t,y,v,q,_))=small,large
    times,i,j=np.intersect1d(s,t,assume_unique=True,return_indices=True)
    first=max(start,other)
    if len(times)<18:
        return {}
    offset=x[i]-y[j]
    delta=p[i]-q[j]
    found={}
    for end in range(first,last+1,HZ//2):
        use=(times>=end-2*HZ)&(times<end)
        if use.sum()<18 or np.ptp(times[use])<18:
            continue
        a,b=i[use],j[use]
        if not (np.median(w[a]/v[b],axis=0)<=.72).all():
            continue
        d=offset[use]
        residual=np.linalg.norm(d-np.median(d,axis=0),axis=2)/v[b]
        if (not (np.median(np.abs(d)/v[b,:,None],axis=0)<[1.1,.2]).all()
                or not (np.quantile(residual,.8,axis=0)<.10).all()):
            continue
        found.setdefault('image',end)
        rel=delta[use]
        scatter=np.linalg.norm(rel-np.median(rel,axis=0),axis=1)
        if (np.median(np.linalg.norm(rel,axis=1))<=10. and np.quantile(scatter,.8)<=5.
                and np.median(size[a])<5.5):
            found['stereo']=end
            break
    return found


def withheld(group):
    """Earliest suppression boundary, persistent for this short locked ID only."""
    tracks={key:(obj.lock_slot,features(group.lenses,obj.matches))
            for key,obj in group.tracks.items()}
    result={'image':{},'stereo':{}}
    for small,large in permutations(tracks,2):
        for policy,slot in compare(tracks[small],tracks[large],group.last).items():
            stops=result[policy]
            stops[small]=min(slot,stops.get(small,slot))
    return result
