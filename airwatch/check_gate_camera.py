"""Standard-library cross-check of first synthetic image decisions and reasons for failure."""
from itertools import product
from math import isfinite

from .check_block_camera import CASES,PROFILES as OLD,partitions,check_panels,identifier
from .check_archive import read,rows,verify_files,METRICS
from .check_confirmation import PLAN

PROFILES = (*OLD,'reset_switch')
ASSOCIATIONS = ('ordinary','historical')
METHODS = ('angle60','linked','gate')
LOSSES = ('unavailable','contaminated','silent','unverified','unfitted','direction_failed','late','imprecise')
FIELDS = ('stations','ready','quiet','early','raw','fitted','unknown','wrong','competed','provisional','recent',
          'signed','prompt','accurate','recent_accurate','competed_accurate','provisional_accurate',
          'jump','level','block',*LOSSES,
          *(k+'_'+ref+'_'+action for k,ref,action in product(
              ('accurate','raw'),('ordinary','linked'),('gained','lost'))))


def counts(row,n):
    x = {k:int(row[k]) for k in FIELDS}
    sc,p,c,a,m = (row[k] for k in ('scope','profile','case','association','method'))
    if (min(x.values())<0 or max(x.values())>n or x['stations']!=n
            or not x['accurate']<=x['prompt']<=x['signed']<=min(x['fitted'],x['quiet'])
            or not x['fitted']<=x['raw']<=x['ready'] or x['raw']!=x['jump']+x['level']+x['block']
            or m=='angle60' and x['block'] or m!='linked' and x['raw']!=x['fitted']
            or x['unknown']+x['wrong']+max(x['signed'],x['recent'])>x['raw']
            or not x['competed']<=x['provisional']<=x['raw'] or a=='ordinary' and x['competed']
            or not x['competed_accurate']<=x['provisional_accurate']<=min(x['accurate'],x['provisional'])
            or x['recent_accurate']>min(x['accurate'],x['recent']) or x['competed_accurate']>x['competed']):
        raise ValueError('bad image attribution')
    failures = sum(x[k] for k in LOSSES)
    if c in CASES[:3]:
        if failures or x['signed']:
            raise ValueError('control scored as a measured change')
    elif (failures+x['accurate']!=n or x['unavailable']+x['ready']!=n
          or x['contaminated']>n-x['quiet'] or x['silent']>n-x['raw']
          or x['unverified']>x['unknown']+x['wrong'] or x['unfitted']>x['raw']-x['fitted']
          or x['late']!=x['signed']-x['prompt'] or x['imprecise']!=x['prompt']-x['accurate']):
        raise ValueError('losses do not reconcile')
    for k in ('time','error','age','right_abs','up_abs'):
        lo,hi = row[k+'_p50'],row[k+'_p95']
        if (int(row[k+'_n'])!=x['signed'] or not x['signed'] and (lo or hi)
                or x['signed'] and (not 0.<=float(lo)<=float(hi) or not isfinite(float(hi))
                                    or k=='time' and float(hi)>=9. or k=='age' and float(hi)>=16.)):
            raise ValueError('invalid measured quantile')
    return x


def reconcile(data,clips):
    parts = partitions(clips)
    sizes = {s:12*n for part in parts for s,n in part.items()}
    sizes['all'] = 288
    expected = set(product(sizes,PROFILES,CASES,ASSOCIATIONS,METHODS))
    index = {}
    for r in data:
        key = r['scope'],r['profile'],r['case'],r['association'],r['method']
        if key not in expected:
            raise ValueError('unknown image panel')
        expected.remove(key)
        index[key] = counts(r,sizes[key[0]])
    if expected:
        raise ValueError('missing image panel')
    check_panels(index,parts,FIELDS)
    for (s,p,c,a,m),x in index.items():
        ctrl = index[s,p,'noisy',a,m]
        if (x['quiet']!=ctrl['quiet'] or x['early']!=ctrl['early']
                or ctrl['quiet']+ctrl['raw']>ctrl['ready'] or ctrl['early']+ctrl['quiet']>sizes[s]):
            raise ValueError('different control')
        for label,ref in [('ordinary',index[s,p,c,'ordinary',m]),('linked',index[s,p,c,a,'linked'])]:
            for k in ('raw','accurate'):
                g,l = x[k+'_'+label+'_gained'],x[k+'_'+label+'_lost']
                if (g-l!=x[k]-ref[k] or g>min(x[k],sizes[s]-ref[k]) or l>min(ref[k],sizes[s]-x[k])
                        or ref is x and (g or l)):
                    raise ValueError('paired totals differ')
    return index


def compare(index,original,refit,historical):
    baseline = {(r['scope'],r['profile'],r['case'],r['method']):r for r in original}
    fitted = {(r['profile'],r['axis']):r for r in refit if r['method']=='linked'}
    earlier = {(r['scope'],r['profile'],r['case']):r for r in historical if r['method']=='linked'}
    for (s,p,c,a,m),x in index.items():
        if p not in OLD or m=='gate':
            continue
        if a=='ordinary':
            b = baseline[s,p,c,'angle60' if m=='angle60' else 'robust45']
            keys = ['raw','wrong','unknown','ready','quiet']
            if m=='angle60':
                keys.extend(['signed','accurate'])
            elif s=='all' and c not in CASES[:3] and x['accurate']!=int(fitted[p,c]['accurate']):
                raise ValueError('refit result changed')
        elif m=='linked' and p in ('nominal','quick','switch'):
            b = earlier[s,p,c]
            keys = ['raw','wrong','unknown','competed','quiet','accurate','signed','provisional_accurate']
        else:
            continue
        if any(x[k]!=int(b[k]) for k in keys):
            raise ValueError(f'earlier baseline changed {s} {p} {c} {a} {m}')


def audit(folder):
    for dest in (folder,METRICS/'block_891',METRICS/'refit_896',METRICS/'historical_900'):
        verify_files(dest)
    meta = read(folder/'manifest.json')
    plan = meta['plan']
    clips = plan['clips']
    jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(clips),PROFILES)]
    if (meta['jobs']!=1728 or plan['experiment']!='camera905' or plan['split']!='development'
            or plan['winner']!=read(PLAN)['winner'] or tuple(plan['methods'])!=METHODS
            or tuple(plan['profiles'])!=PROFILES or tuple(plan['cases'])!=CASES
            or tuple(plan['associations'])!=ASSOCIATIONS or identifier(jobs)!=plan['tasks']
            or clips!=read(METRICS/'block_891'/'manifest.json')['plan']['clips']):
        raise ValueError('wrong camera schedule')
    index = reconcile(rows(folder/'summary.csv'),clips)
    compare(index,*(rows(METRICS/d/'summary.csv') for d in ('block_891','refit_896','historical_900')))
    return sum(x['stations'] for key,x in index.items() if key[0]=='all')


if __name__=='__main__':
    print('Verified',audit(METRICS/'camera_905'))
