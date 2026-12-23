"""Development allowances for steps after selecting a first discrepancy."""
import numpy as np

SHAPES = ('pooled','worst','constant','floor','quadrature')
FITS = ('linked','optical','enu')
EPS = 1.e-8


def radius(scale,shape,b,k):
    s = np.asarray(scale,float)
    if (shape not in SHAPES or not 0.<=k<1.e5 or not 0.<=b<1.e5
            or not np.all(np.isfinite(s)) or np.any(s<=0.)):
        raise ValueError('expected an eligible step and finite allowance')
    return (np.hypot(b,k*s) if shape=='quadrature' else np.maximum(b,k*s))+EPS


def tail(values):
    return float(np.quantile(values,.95,method='higher'))


def parameters(samples):
    """Each group contains minimum target distances and observed scales."""
    groups = [(np.asarray(q,float),np.asarray(s,float)) for q,s in samples]
    if not groups or any(q.shape!=s.shape or q.ndim!=1 or not len(q)
            or not np.isfinite(q).all() or not np.isfinite(s).all()
            or np.any(q<0.) or np.any(s<=0.) for q,s in groups):
        raise ValueError('invalid calibration groups')
    scale = np.concatenate([s for q,s in groups])
    error = np.concatenate([q for q,s in groups])
    def candidate(shape,b,k):
        r = radius(scale,shape,b,k)
        if shape!='pooled' and any(np.mean(q<=radius(s,shape,b,k))<.95 for q,s in groups):
            raise ValueError('insufficient profile coverage')
        return dict(b=b,k=k,mean_radius=float(r.mean()),count=len(r),covered=int((error<=r).sum()))
    out = dict(pooled=candidate('pooled',0.,tail(error/scale)),
               worst=candidate('worst',0.,max(tail(q/s) for q,s in groups)),
               constant=candidate('constant',max(tail(q) for q,s in groups),0.))
    for shape in ('floor','quadrature'):
        choices = []
        for b in range(31):
            def needed(q,s):
                if shape=='floor':
                    return np.where(q>b,q/s,0.)
                return np.sqrt(np.maximum(q*q-b*b,0.))/s
            k = max(tail(needed(q,s)) for q,s in groups)
            choices.append(candidate(shape,float(b),k))
        out[shape] = min(choices,key=lambda row:(row['mean_radius'],row['b']))
    return out


def summarize(data,method,shape,params):
    """Summarize measured rows only. All fields are geometric diagnostics."""
    error,scale,nearest,up = data
    r = radius(scale,shape,params['b'],params['k'])
    if (method not in FITS or not len(r) or not np.isfinite(data).all() or np.any(data<0.)
            or np.any(up>nearest+1.e-6)):
        raise ValueError('invalid measured sample')
    covered = error<=r
    positive = nearest>r
    return dict(measured=len(r),covered=int(covered.sum()),positive=int(positive.sum()),
                positive_covered=int((positive&covered).sum()),vertical_exclusion=int((up>r).sum()),
                mean_radius_m=round(float(r.mean()),7),median_radius_m=round(float(np.median(r)),7),
                median_lower_m=round(float(np.median(np.maximum(nearest-r,0.))),7))
