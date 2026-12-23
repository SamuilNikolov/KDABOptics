"""Verify interruption controls, all eligibility counts and the paired image tables."""
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_delivery import check_panels,partitions
from .check_pass import identifier

POLICIES = ('contrast','timed','guarded','strict')
SETTINGS = ('matched','larger_noise','long6','quick6','rough_bearing','switch','clock','combined')
CASES = ('noisy','delay','radial150','side10','side25','side100','up10','mixed','drift2')
MASKS = ('first','brief','late','expired')
ACTORS = ('C172P','DA42','DA62','A320neo','B739')
CONTROL = ('scheduled','measured','anchors',*POLICIES)
CAMERA = ('stations','eligible','verified','quiet','raw','wrong','unknown','checked','signed',
          'exact','within5','prompt5','error_n','time_n')


def circuits(plan,data):
    tasks = [dict(actor=a,seed=i,profile=p) for i,a,p in product(range(20),ACTORS,SETTINGS)]
    if (plan['experiment']!='occlusion884' or plan['repeats']!=20
            or tuple(plan['profiles'])!=SETTINGS or identifier(tasks)!=plan['tasks']):
        raise ValueError('different gap controls')
    expected = set(product(('all',*ACTORS),SETTINGS,(0,1,2)))
    index = {}
    for r in data:
        k = scope,profile,lost = r['scope'],r['profile'],int(r['lost'])
        if k not in expected:
            raise ValueError('unexpected gap control')
        expected.remove(k)
        n = 100 if scope=='all' else 20
        seconds = 74400 if scope=='all' else 20*(600 if scope in ACTORS[:3] else 960)
        a = {f:int(r[f]) for f in CONTROL}
        if (int(r['seconds'])!=seconds or int(r['circuits'])!=n
                or a['scheduled']!=(seconds//5-n)//(2 if lost else 1)
                or not 0<=a['strict']<=a['guarded']<=a['timed']<=a['contrast']<=a['anchors']<=a['measured']<=a['scheduled']
                or profile!='combined' and a['measured']!=a['scheduled']):
            raise ValueError('inconsistent circuit exposure')
        index[k] = a
    if expected:
        raise ValueError('missing controls')
    check_panels(index,[ACTORS],CONTROL)
    for (s,p,n),a in index.items():
        if n==0 and any(a[f]!=index[s,p,1][f]+index[s,p,2][f] for f in CONTROL):
            raise ValueError('unreconciled gap lengths')
    return sum(index['all',p,0]['scheduled'] for p in SETTINGS)


def camera(plan,data):
    tasks = [dict(seed=i,clip=name,mask=m) for i,name,m in product(range(12),sorted(plan['clips']),MASKS)]
    if (plan['experiment']!='occlusion885' or tuple(plan['masks'])!=MASKS
            or tuple(plan['cases'])!=CASES or identifier(tasks)!=plan['tasks'] or len(plan['clips'])!=24):
        raise ValueError('different image trial')
    parts = partitions(plan['clips'])
    sizes = {k:12*n for part in parts for k,n in part.items()}
    sizes['all'] = 288
    expected = set(product(sizes,MASKS,CASES,POLICIES))
    index = {}
    for r in data:
        k = s,p,c,m = r['scope'],r['mask'],r['case'],r['method']
        if k not in expected:
            raise ValueError('unexpected recovery arm')
        expected.remove(k)
        a = {f:int(r[f]) for f in CAMERA}
        if (min(a.values())<0 or a['stations']!=sizes[s]
                or not a['verified']<=a['eligible']<=a['stations']
                or not a['checked']<=a['raw']-a['wrong']-a['unknown']<=a['verified']
                or a['raw']>a['eligible'] or a['quiet']>a['stations']
                or not a['exact']<=a['signed']<=a['checked']<=a['quiet']
                or not a['prompt5']<=a['within5']<=a['signed']
                or c in ('noisy','delay','radial150','drift2') and a['signed']
                or c=='noisy' and (a['quiet']>a['verified'] or a['quiet']+a['raw']>a['stations'])):
            raise ValueError('inconsistent camera results')
        for field in ('error','time'):
            lo,hi = r[field+'_p50'],r[field+'_p95']
            if a[field+'_n']!=a['signed']:
                raise ValueError('unexpected conditional sample count')
            if a['signed']:
                if not 0.<=float(lo)<=float(hi) or not isfinite(float(hi)) or field=='time' and float(hi)>=9.:
                    raise ValueError('invalid quantile')
            elif lo not in (None,'') or hi not in (None,''):
                raise ValueError('missing denominator')
        index[k] = a
    if expected:
        raise ValueError('missing camera arms')
    check_panels(index,parts,CAMERA)
    for (s,p,c,m),a in index.items():
        base = index[s,p,c,'contrast']
        prior = index[s,p,c,POLICIES[max(0,POLICIES.index(m)-1)]]
        if (any(a[f]!=base[f] for f in ('eligible','verified')) or a['raw']>prior['raw']
                or a['quiet']!=index[s,p,'noisy',m]['quiet']):
            raise ValueError('changed support across thresholds')
    return sum(a['stations'] for k,a in index.items() if k[0]=='all')


def reconcile(mode,plan,data):
    if tuple(plan['policies'])!=POLICIES or plan['split']!='development':
        raise ValueError('wrong policy or split')
    return {'controls':circuits,'recorded':camera}[mode](plan,data)


def verify(mode,root=METRICS):
    folder = root/('occlusion_'+{'controls':'884','recorded':'885'}[mode])
    verify_files(folder)
    metadata = read(folder/'manifest.json')
    plan = metadata['plan']
    if mode=='recorded':
        base = read(root/'cadence_836'/'manifest.json')['plan']
        if plan['source']!=identifier(base) or plan['clips']!=base['clips']:
            raise ValueError('changed camera source')
    total = reconcile(mode,plan,rows(folder/'summary.csv'))
    if total!=metadata['total'] or total!={'controls':118240,'recorded':41472}[mode]:
        raise ValueError('wrong number of comparisons')
    return total


if __name__=='__main__':
    for mode in ('controls','recorded'):
        print(mode,verify(mode))
