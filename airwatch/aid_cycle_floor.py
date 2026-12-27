"""Bound the current displacement against early fixes in a contiguous optical link."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import aid_cycle_trials as study
from . import aid_floor as parent
from .epoch_shift import GAP,HISTORY
from .history_floor import LEVELS,credit,lower,maxima,predict,quantile
from .split_scan_model import owners

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/aid_cycle.json'
METHODS = ('ray','verified','match','single','pair','allow','intersect','fit_pair','fit_ray')
LEARN = ('fit_pair','fit_ray')


def progress(rows,ns,active):
    """Subtract trapezoidal travel from observed position changes.

    Walk backwards up to eleven links. Keep the two oldest residuals,
    relative to the present, without cumulative sums across histories.
    """
    if len(active)!=len(rows) or ns.sum()!=len(rows) or np.any(ns<0):
        raise ValueError('unaligned history')
    t,p,v = rows[:,2],rows[:,3:6],rows[:,6:9]
    speed = np.linalg.norm(v,axis=1)
    direction = v/np.maximum(.1,speed[:,None])
    i = np.arange(len(rows))
    owner = owners(ns)
    eligible = active.copy()
    travel = np.zeros_like(p,dtype=float)
    old,second,span = np.zeros((3,len(rows)))
    count = np.zeros(len(rows),int)
    for n in range(1,HISTORY):
        j = np.maximum(i-n,0)
        k = np.maximum(i-n+1,0)
        dt = t[k]-t[j]
        eligible &= ((i>=n)&(owner[i]==owner[j])&active[j]&(rows[k,1]==0.)
                     &(dt>=.25)&(dt<=GAP)&((direction*direction[j]).sum(1)>.94))
        if not eligible.any():
            break
        travel[eligible] += (.5*dt[:,None]*(v[k]+v[j]))[eligible]
        gap = ((p-p[j]-travel)*direction).sum(1)
        second[eligible] = old[eligible]
        old[eligible] = gap[eligible]
        span[eligible] = (t-t[j])[eligible]
        count += eligible
    return old,second,span,count


def extract(rows,x,ns):
    q = parent.extract(rows,x,ns,True)
    d,s,active = q['ray']
    h,_,_ = q['verified']
    u,v,span,count = progress(rows,ns,active)
    mean = .5*(u+v)
    speed = np.linalg.norm(rows[:,6:9],axis=1)
    err = np.hypot(np.hypot(4.,.07*speed),.8*span)
    one = (count>=2)&(d*u>0.)
    both = (count>=3)&(d*mean>0.)
    minimum = np.sign(d)*np.minimum(abs(d),abs(mean))
    extra = np.column_stack((span,count,np.log(err),np.arcsinh(mean/err),
                             np.arcsinh(abs(u-v)/err),np.arcsinh(abs(mean-h)/err),
                             np.arcsinh(abs(mean-d)/s),np.arcsinh(np.sign(d)*mean/err),
                             np.arcsinh(abs(mean)/err),np.arcsinh(speed/err)))
    return dict(ray=q['ray'],verified=q['verified'],match=q['match'],
                single=(u,err,one),pair=(mean,err,both),allow=(mean,err,both),
                intersect=(minimum,err,both),fit_pair=(mean,err,both),fit_ray=q['ray'],
                features=np.column_stack((q['features'],extra)),speed=speed,base=q)


def components(inp,weights):
    for key in METHODS:
        d,s,active = inp[key]
        budget = .30*inp['speed'] if key=='allow' else 0.
        if key in LEARN:
            budget = predict(inp['features'],weights[key])*s
        yield key,(d,budget,s,active)


def baseline():
    raw = parent.MODEL.read_bytes().replace(b'\r\n',b'\n')
    return parent.validate(json.loads(raw)),sha256(raw).hexdigest()


def build(folder):
    meta,rows,x,ns = study.data(folder,'dev')
    q = extract(rows,x,ns)
    labels = parent.targets(meta)
    ncase = len(study.CASES)
    stop = 24*len(study.clips('train'))*3*ncase
    end = ns[:stop].sum()
    weights = {}
    for key in LEARN:
        d,s,valid = q[key]
        use = (np.arange(len(rows))<end)&valid
        y = (abs(d)-credit(d,labels))/s
        weights[key] = quantile(q['features'][use],y[use])
    cuts = {}
    for key,(d,b,s,ok) in components(q,weights):
        excess = (abs(d)-b-credit(d,labels))/s
        peaks = maxima(np.where(ok,excess,-np.inf)[end:],ns[stop:],ncase)
        cuts[key] = parent.thresholds(peaks)
    result = dict(version=1,levels=list(LEVELS),weights=weights,cuts=cuts,source=baseline()[1])
    validate(result)
    return result


def validate(spec):
    old,digest = baseline()
    if spec['version']!=1 or spec['levels']!=list(LEVELS) or spec['source']!=digest:
        raise ValueError('changed baseline')
    for key in LEARN:
        for k in ('center','sd','coef'):
            v = np.asarray(spec['weights'][key][k],float)
            if (v.shape!=(44+int(k=='coef'),) or not np.isfinite(v).all()
                    or k=='sd' and (v<=0.).any()):
                raise ValueError('bad fitted allowance')
    for key in METHODS:
        c = np.asarray(spec['cuts'][key],float)
        if (c.shape!=(len(LEVELS),) or not np.isfinite(c).all()
                or (c<0.).any() or np.any(np.diff(c)>0.)):
            raise ValueError('invalid calibration')
    return old


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec


def limits(q,old,spec,j):
    for key,part in components(q,spec['weights']):
        yield key,lower(part,spec['cuts'][key][j]),part
    original = dict(parent.components(q['base'],old['weights']['both']))
    for key in ('verified','match','learn_step','learn_ray'):
        for label,cal in (('fixed','both'),('stress','stress')):
            part = original[key]
            yield label+'_'+key,lower(part,old['cuts'][cal][key][j]),part
