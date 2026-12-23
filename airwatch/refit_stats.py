"""Group first-alert outcomes before calibration. No detector or reference geometry is changed."""
import numpy as np

from .refit_trials import METHODS,FIELDS

TARGETS = ('means','linked','optical','enu')
NAMES = ('time','early','quiet','raw',*FIELDS)
EXCLUDE = ('control','radial','ramp','drift2')


def measures(a):
    x = {k:a[:,i] for i,k in enumerate(NAMES)}
    raw = x['raw']==1
    valid = raw & (x['quiet']==1) & np.isfinite(x['error'])
    signed = valid & (x['aligned']==1)
    prompt = signed & (x['time']<=2.)
    return x,dict(raw=raw,measured=valid,signed=signed,prompt=prompt,accurate=prompt&(x['error']<=5.))


def calibration(groups):
    by_method = {k:[] for k in TARGETS}
    for (family,part,p,ms,axis,size,m),values in groups.items():
        if family not in ('circuit','maneuver') or part!='calibration' or axis in EXCLUDE or m not in TARGETS:
            continue
        x,flags = measures(values)
        ix = flags['measured']
        by_method[m].append(x['time_error'][ix]/x['scale'][ix])
    result = {}
    for k,v in by_method.items():
        sample = np.concatenate(v)
        if not len(sample) or not np.all(np.isfinite(sample)) or np.any(sample<0):
            raise ValueError('invalid scale calibration')
        multiplier = float(np.quantile(sample,.95,method='higher'))
        result[k] = dict(count=len(sample),multiplier=multiplier,covered=int((sample<=multiplier).sum()))
    return result


def summarize(group,m,reference,calibration,step=True):
    x,flags = measures(group)
    valid = flags['measured']
    accurate = flags['accurate']
    result = dict(stations=len(group),**{k:int(v.sum()) for k,v in flags.items()})
    if m!='enu':
        result.update(gained=int((accurate&~reference).sum()),lost=int((reference&~accurate).sum()))
    def quantiles(name,values):
        q = np.quantile(values[valid],[.5,.95]) if valid.any() else [None,None]
        for label,v in zip(('p50','p95'),q):
            result[name+'_'+label] = round(float(v),7) if v is not None else ''
    quantiles('time',x['time'])
    quantiles('error',x['error'])
    if m=='original':
        return result
    if step:
        result['exact'] = int((valid&(x['split_error']==0.)).sum())
        quantiles('onset_error',abs(x['split_error']))
    radius = x['scale']*calibration[m]['multiplier']
    lower = np.maximum(x['nearest']-radius,0.)
    covered = x['time_error']/x['scale']<=calibration[m]['multiplier']
    result.update(covered=int((valid&covered).sum()),positive=int((valid&(lower>0.)).sum()),
                  positive_covered=int((valid&covered&(lower>0.)).sum()),
                  up_positive=int((valid&(x['up_min']>radius)).sum()),
                  up_correct=int((valid&(x['up_min']>radius)&(x['up_aligned']==1)).sum()),
                  up_accurate=int((valid&(abs(x['up_error'])<=5.)&(x['up_aligned']==1)&(x['time']<=2.)).sum()),
                  timing_compatible=int((flags['prompt']&(x['time_error']<=5.)).sum()))
    for name,v in [('required',x['time_error']),('radius',radius),('lower',lower),
                   ('up_error',abs(x['up_error'])),('planar_error',x['planar_error']),
                   ('width',x['width'])]:
        quantiles(name,v)
    return result


def report(groups,scales):
    for key,group in sorted(groups.items()):
        family,part,p,ms,axis,size,m = key
        common = dict(family=family,part=part,profile=p,delay_ms=ms,axis=axis,size=size,method=m)
        reference = measures(groups[(*key[:-1],'original')])[1]['accurate']
        yield dict(common,**summarize(group,m,reference,scales,axis not in EXCLUDE))
