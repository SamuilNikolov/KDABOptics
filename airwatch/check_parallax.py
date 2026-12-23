"""Standard-library audit of optical station and report-comparison panels."""
from collections import Counter
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_pass import identifier

SHIFTS = (('forward',25),('forward',50),('forward',150),('up',10),('up',25),('north',25),('east',25))
PROFILES = ('tight','standard','wide','reference2','guard20','ignore20','yaw_shared','yaw_split','pitch_bias')
LAYOUTS = ('along','across')
BASELINES = (.5,10,25,50,100,200)
RULES = ('unique','widest')
STATES = ('absent','ambiguous','inconsistent','verified','unknown','wrong')
COUNTS = ('stations',*STATES,'open','false_any','false_component','raw','wrong_raw','matched','signed',
          'reverse','narrow','within25','within5','width_n','mid_error_n')


def inventory(plan,roster):
    tasks = []
    if plan['mode']=='analytical':
        actors = ('C172P','DA42','DA62','A320neo','B739')
        phases = ('rotation','liftoff','crosswind','downwind','base','final','flare','exit')
        expected = {(a,p,i) for a,p,i in product(actors,phases,range(8))}
        fields = ('actor','phase','seed')
    elif plan['mode']=='mixed' and len(plan['clips'])==24:
        expected = set(product(plan['clips'],(150,300,420),range(12)))
        fields = ('clip','frame','seed')
    else:
        raise ValueError('unknown roster')
    panels = [Counter() for _ in range(4)]
    for row in roster:
        k = tuple(row[f] for f in fields)
        if k not in expected or len(row['groups'])!=4:
            raise ValueError('duplicate or invalid station')
        expected.remove(k)
        tasks.append(dict(zip(fields,k)))
        r,a = row['range_m'],row['aspect_deg']
        if not 0.<r<float('inf') or not 0.<=a<=180. or row['candidates']<0:
            raise ValueError('invalid geometry')
        if plan['mode']=='mixed':
            names = [*k[0].rsplit('_',2),'frame'+str(k[1])]
        else:
            names = [k[1],k[0],'near' if r<1000 else 'middle' if r<2500 else 'far',
                     'nose' if a<45. else 'side' if a<135. else 'tail']
        if names!=row['groups']:
            raise ValueError('incorrect station subgroup')
        for group,name in zip(panels,names,strict=True):
            group[name] += 1
    if expected or identifier(tasks)!=plan['roster']:
        raise ValueError('incomplete station list')
    return panels


def reconcile(plan,data,roster):
    if (tuple(plan['baselines'])!=BASELINES or tuple(plan['profiles'])!=PROFILES
            or tuple(map(tuple,plan['shifts']))!=SHIFTS or plan['split']!='development'
            or tuple(plan['rules'])!=RULES or tuple(plan['layouts'])!=LAYOUTS):
        raise ValueError('unexpected parallax experiment')
    parts = inventory(plan,roster)
    sizes = {scope:n for g in parts for scope,n in g.items()}
    keys = set(product(('all',),LAYOUTS,BASELINES,PROFILES,RULES,SHIFTS))
    keys.update(product(sizes,LAYOUTS,BASELINES,('standard',),('unique',),SHIFTS))
    sizes['all'] = len(roster)
    index,exposure,controls = {},{},{}
    for r in data:
        s,l,m,p,k = r['scope'],r['layout'],float(r['metres']),r['profile'],r['rule']
        key = s,l,m,p,k,(r['axis'],int(r['dose']))
        if key not in keys:
            raise ValueError('extra parallax comparison')
        keys.remove(key)
        a = {f:int(r[f]) for f in COUNTS}
        n,v = a['stations'],a['verified']
        if (min(a.values())<0 or n!=sizes[s] or sum(a[f] for f in STATES)!=n
                or a['raw']>v+a['wrong']+a['unknown'] or a['wrong_raw']>a['wrong']+a['unknown']
                or a['matched']+a['false_any']!=v or a['false_component']>a['false_any']
                or a['signed']>a['matched'] or a['signed']+a['reverse']+a['wrong_raw']>a['raw']
                or not a['within5']<=a['within25']<=min(a['signed'],a['width_n'])
                or a['narrow']>a['within25'] or a['width_n']!=a['mid_error_n']
                or a['open']+a['width_n']!=v or k=='widest' and a['ambiguous']):
            raise ValueError('invalid sign, support or coverage accounting')
        for field in ('width','mid_error'):
            x,y = r[field+'_p50'],r[field+'_p95']
            if a[field+'_n']:
                if not (18. if field=='width' else 0.)<=float(x)<=float(y) or not isfinite(float(y)):
                    raise ValueError('invalid interval statistics')
            elif x not in (None,'') or y not in (None,''):
                raise ValueError('unavailable statistics')
        exp = tuple(a[j] for j in (*STATES,'false_any','matched'))
        if exposure.setdefault(key[:-1],exp)!=exp:
            raise ValueError('report shift selected optical evidence')
        base = (a['open'],a['false_component'],a['width_n'],r['width_p50'],r['mid_error_p50'])
        if controls.setdefault((*key[:-1],r['axis']),base)!=base:
            raise ValueError('inconsistent controls at new dose')
        index[key] = a
    if keys:
        raise ValueError('incomplete summary')
    total = 0
    for (s,l,m,p,k,f),a in index.items():
        if s!='all':
            continue
        total += a['stations']
        if plan['mode']=='analytical' and (a!=index[s,l,m,p,'unique',f] or a['wrong'] or a['unknown']):
            raise ValueError('analytical rule mismatch')
        if p=='standard' and k=='unique':
            for g in parts:
                if any(sum(index[name,l,m,p,k,f][j] for name in g)!=a[j] for j in COUNTS):
                    raise ValueError('unreconciled subgroups')
    return total


def verify(mode,root=METRICS):
    study = {'analytical':'881','mixed':'882'}[mode]
    folder = root/('parallax_'+study)
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    if plan['mode']!=mode or plan['experiment']!='parallax'+study:
        raise ValueError('wrong experiment')
    if mode=='mixed':
        base = read(root/'cadence_836'/'manifest.json')['plan']
        if plan['source']!=identifier(base) or plan['clips']!=base['clips']:
            raise ValueError('changed primary camera observations')
    total = reconcile(plan,rows(folder/'summary.csv'),manifest['roster'])
    if total!=manifest['comparisons'] or total!={'analytical':483840,'mixed':1306368}[mode]:
        raise ValueError('incorrect comparison count')
    return total


if __name__=='__main__':
    for mode in ('analytical','mixed'):
        print(mode,verify(mode),'comparisons verified')
