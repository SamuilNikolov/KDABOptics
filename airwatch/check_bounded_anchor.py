"""Validate the six-way physical correction table without the private traces."""
from .check_anchor_comparison import (
    CONFIGS, OPT, PROFILES, RAD, ROOT, SKIES, TYPES, reconcile, table,
)

METHODS=('anchor','offset','half','cap1','cap2','cap4')
KEYS=('profile','method','grouping','value')


def check(root=ROOT):
    original=table(root/'anchor_comparison.csv',KEYS)
    data=table(root/'bounded_anchor.csv',KEYS)
    if len(data)!=264:
        raise ValueError('incomplete physical correction study')
    for key,r in data.items():
        p,m,g,v=key
        anchor=original[p,'anchor',g,v]
        if r.keys()!=anchor.keys() or any(
            r[k]!=anchor[k] for k in ('recordings','passages','scheduled','ticks')
        ):
            raise ValueError('schedule changed')
        if m in ('anchor','offset') and any(
            r[k]!=original[key][k] for k in r if not k.startswith('shared_')
        ):
            raise ValueError('raw controls changed')
        if (not 0<=r['shared_positions']<=r['positions']<=r['ticks']
                or not 0<=r['shared_usable']<=r['usable']<=r['scheduled']
                or sum(r[k] for k in ('usable','early_short','late_short','unsupported'))!=r['scheduled']):
            raise ValueError('invalid support')
        for denom in ('positions','usable'):
            shared=r['shared_'+denom]
            if shared!=data[p,'anchor',g,v]['shared_'+denom] or shared<anchor['shared_'+denom]:
                raise ValueError('mismatched common set')
            # Here all six arms share every supported baseline observation.
            if shared!=anchor[denom]:
                raise ValueError('missing baseline result')
        for prefix in ('','shared_'):
            n=r[prefix+'usable']
            if (r[prefix+'unresolved']+r[prefix+'false_direction']>n or
                    any(not r[prefix+s+'15']<=r[prefix+s+'25']<=r[prefix+s+'40']<=n
                        for s in ('minus','plus'))):
                raise ValueError('invalid calls')
            for field in OPT+RAD:
                size=r[prefix+('positions' if field in OPT else 'usable')]
                if (r[prefix+field] is None)!=(size==0):
                    raise ValueError('missing metric or scored empty group')
        for k in r:
            if k.startswith('shared_') and r['positions']==r['shared_positions'] and r['usable']==r['shared_usable']:
                if r[k]!=r[k[7:]]:
                    raise ValueError('different estimates on identical support')
    for p in PROFILES:
        for m in METHODS:
            total=data[p,m,'all','all']
            for group,values in [('sky',SKIES),('aircraft',TYPES),('config',CONFIGS)]:
                reconcile(total,[data[p,m,group,v] for v in values])
    return len(data)


if __name__=='__main__':
    print('Checked',check(),'bounded position groups')
