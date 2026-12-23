"""Audit control exposure, branch attribution and range splits without replay dependencies."""
from itertools import product

from .check_archive import METRICS,read,rows,verify_files

FIELDS = ('packets','eligible','active','level','jump','both')
ACTORS = ('C172P','DA42','DA62','A320neo','B739')
METHODS = ('joint5','angle30','angle60','angle90')
SPLITS = ('near','middle','far')


def reconcile(plan,data):
    settings = [('nominal','steady'),('quick','steady'),('slow','steady'),('persistent_optics','steady')]
    settings.extend(('combined',k) for k in ('steady','delayed','interrupted','both'))
    if (plan['experiment']!='angle887' or plan['split']!='development' or plan['range_bins']!=[2500.,5000.]
            or plan['thresholds']!=dict(zip(METHODS,(0.,.03,.06,.09),strict=True))):
        raise ValueError('unknown methods or cutoffs')
    index = {}
    for r in data:
        key = tuple(r[k] for k in ('profile','mode','scope','distance','method'))
        counts = tuple(int(r[f]) for f in FIELDS)
        n,e,a,l,j,b = counts
        starts = l+j+b
        if key in index or min(counts)<0 or not starts<=a<=e<=n:
            raise ValueError('invalid control counts')
        for col,v in [('hours',n/18000),('episodes',starts),('episodes_per_hour',18000*starts/n if n else None),
                      ('active_fraction',a/e if e else None)]:
            if v is None:
                if r[col] not in ('',None):
                    raise ValueError('unexpected rate on empty group')
            elif not abs(float(r[col])-v)<1.e-8:
                raise ValueError('inconsistent exposure rate')
        index[key] = counts
    scopes = ('all',*ACTORS)
    bins = ('all',*SPLITS)
    if len(index)!=len(settings)*len(scopes)*len(bins)*len(METHODS):
        raise ValueError('unexpected table inventory')
    for (p,m),a,d in product(settings,scopes,bins):
        group = [index[p,m,a,d,k] for k in METHODS]
        if len({x[:2] for x in group})!=1 or any(x[2]<y[2] for x,y in zip(group,group[1:])):
            raise ValueError('non-nested methods')
        if d=='all' and a!='all':
            size = 4800 if a in ('A320neo','B739') else 3000
            ready = size-5 if m in ('steady','delayed') else size*9//10
            if group[0][:2]!=(36*size,36*ready):
                raise ValueError('unexpected circuit support')
        for k,entry in zip(METHODS,group,strict=True):
            parts = []
            if a=='all':
                parts.append([index[p,m,x,d,k] for x in ACTORS])
            if d=='all':
                parts.append([index[p,m,a,x,k] for x in SPLITS])
            for part in parts:
                if entry!=tuple(map(sum,zip(*part,strict=True))):
                    raise ValueError('inconsistent marginal counts')
    return sum(index[p,m,'all','all','joint5'][0] for p,m in settings)


def verify(root=METRICS):
    folder = root/'angle_887'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    n = reconcile(manifest['plan'],rows(folder/'summary.csv'))
    if n!=manifest['packets'] or n!=5356800:
        raise ValueError('incorrect exposure')
    return n


if __name__=='__main__':
    print('Verified scheduled control packets',verify())
