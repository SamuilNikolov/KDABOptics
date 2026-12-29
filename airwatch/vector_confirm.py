"""Sequential warnings from distinct horizontal position comparisons, with no held votes."""
from dataclasses import dataclass
import numpy as np

# Minimum comparisons, minimum individual projection onto the mean displacement.
RULES={'mean1':(1,None),'mean2':(2,None),'mean3':(3,None),
       'pair15':(2,15.),'pair20':(2,20.),'triple20':(3,20.)}
CUT=20.
CODES=('missing','warming','below','disagree','warn')


@dataclass(frozen=True)
class Sequence:
    vector: np.ndarray
    status: np.ndarray
    n: np.ndarray
    support: np.ndarray


def compare(residual,rule):
    """Return one event per fresh receipt using that prefix only."""
    r=np.asarray(residual,float)
    if (r.ndim!=3 or r.shape[1:]!=(4,2) or np.isinf(r).any()
            or np.any(np.isnan(r).any(2)!=np.isnan(r).all(2))):
        raise ValueError('need four complete pairs or missing rows')
    present=np.isfinite(r[...,0])
    n=present.cumsum(1)
    X=np.where(present[...,None],r,0.)
    v=X.cumsum(1)/np.maximum(1,n[...,None])
    magnitude=np.linalg.norm(v,axis=-1)
    required,threshold=RULES[rule]
    if threshold is None:
        count=n.copy()
    else:
        direction=v/np.where(magnitude>0,magnitude,1.)[...,None]
        projection=direction@np.swapaxes(X,1,2)
        agree=np.tri(4,dtype=bool)&present[:,None,:]&(projection>=threshold)
        count=agree.sum(2)
    status=np.select([~present,n<required,magnitude<CUT,count<required],
                     [0,1,2,3],default=4).astype('u1')
    v[~present]=np.nan
    return Sequence(v,status,n,count)


def tally(seq,truth,shift):
    """Score the last fresh comparison and the first live warning separately."""
    present=seq.status!=0
    if truth.shape!=seq.vector.shape or not np.isfinite(truth[present]).all():
        raise ValueError('invalid evaluation truth')
    total=np.where(present[...,None],truth,0.).cumsum(1)
    reverse=(seq.vector*total).sum(-1)<0.
    shared=seq.status>=2
    warning=seq.status==4
    at=np.where(present,np.arange(4),-1).max(1)
    latest=(at[:,None]==np.arange(4))
    final=warning&latest
    first=warning&(warning.cumsum(1)==1)
    def good(mask):
        return (mask&~reverse).any(1) if shift else mask.any(1)
    return dict(usable=shared.any(1),issued=final.any(1),event=good(final),
                reverse=(final&reverse).any(1),conflict=((seq.status==3)&latest).any(1),
                ever=warning.any(1),first_event=good(first),first_reverse=(first&reverse).any(1),
                withdrawn=warning.any(1)&~final.any(1),by_two=(first[:,:2]&~reverse[:,:2]).any(1),
                by_three=(first[:,:3]&~reverse[:,:3]).any(1))
