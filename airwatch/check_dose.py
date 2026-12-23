"""Standard-library checks on dose counts and empirical response levels."""
from itertools import product
import math

from .check_archive import METRICS,read,rows,verify_files

DIRS = ('az0','az15','az-15','az30','az-30','az45','az-45','az60','az-60',
        'az75','az-75','az90','up','lateral','radial')
SIZES = (3,5,8,10,12,15,20,25,35,50,75,100,150)
FIELDS = ('windows','quiet','raw','paired','signed','by_2s','by_5s','covered')
CONDITIONS = ('matched','larger_noise','short_memory','rough_bearing','time_jitter')
METHODS = ('nominal','fast','peak')


def counts(r,d,n):
    a = {k:int(r[k]) for k in FIELDS}
    hit = a['paired']
    if (min(a.values())<0 or max(a.values())>n or a['windows']!=n
            or not 0<=a['by_2s']<=a['by_5s']<=a['signed']<=hit<=min(a['raw'],a['quiet'])
            or (r['direction'] in ('control','radial') and hit)
            or (r['direction']=='control' and a['raw']+a['quiet']>n)):
        raise ValueError('invalid detection counts')
    for k in ('time_s','first_error_m','late_lower_m','late_truth_m','late_error_m'):
        lo,hi = r[k+'_p50'],r[k+'_p95']
        if not hit and k in ('time_s','first_error_m'):
            if lo or hi:
                raise ValueError('measurement without detection')
            continue
        if (not 0<=float(lo)<=float(hi)<math.inf or k=='time_s' and float(hi)>=9.
                or k=='late_truth_m' and float(hi)>d):
            raise ValueError('invalid percentiles')
    return a


def verify(root=METRICS):
    folder = root/'dose_866'
    verify_files(folder)
    m = read(folder/'manifest.json')
    plan = m['plan']
    if (plan['split']!='development' or plan['experiment']!='dose866'
            or tuple(plan['directions'])!=DIRS or tuple(plan['metres'])!=SIZES
            or plan['hz']!=5 or plan['delays']!=[0,200] or tuple(plan['methods'])!=METHODS
            or plan['seconds']!=9 or plan['repeats']!=8 or tuple(plan['conditions'])!=CONDITIONS
            or len(plan['actors'])!=5 or len(plan['phases'])!=8):
        raise ValueError('unexpected grid')
    groups = [('near','middle','far'),('nose','side','tail'),('banked','level'),
              plan['phases'],plan['actors']]
    arms = set(product(CONDITIONS,(0,200),('all',),METHODS))
    arms.update(('matched',0,s,'fast') for group in groups for s in group)
    needed = set(product(arms,[('control',0),*product(DIRS,SIZES)]))
    index = {}
    sizes = {}
    quiet = {}
    arm = lambda r: (r['condition'],int(r['delay_ms']),r['scope'],r['method'])
    for r in rows(folder/'summary.csv'):
        k = arm(r)
        key = k,(r['direction'],int(r['metres']))
        if key not in needed:
            raise ValueError('unexpected dose')
        needed.remove(key)
        n = sizes.setdefault(k[2],int(r['windows']))
        a = counts(r,key[1][1],n)
        if a['quiet']!=quiet.setdefault(k,a['quiet']):
            raise ValueError('unequal paired controls')
        index[key] = a
    if (needed or sizes['all']!=320 or m['blocks']!=3200 or m['windows']!=3200*196*3):
        raise ValueError('incomplete dose study')
    for ((c,h,s,k),dose),a in index.items():
        if s!='all':
            continue
        if k!='nominal':
            prev = index[(c,h,s,METHODS[METHODS.index(k)-1]),dose]
            if a['raw']>prev['raw'] or a['quiet']<prev['quiet'] or a['covered']<prev['covered']:
                raise ValueError('changed nested decisions')
        if (c,h,k)==('matched',0,'fast'):
            for group in groups:
                if any(a[f]!=sum(index[(c,h,g,k),dose][f] for g in group) for f in FIELDS):
                    raise ValueError('subgroups do not sum to total')
    missing = set(product(arms,DIRS))
    for r in rows(folder/'levels.csv'):
        k = arm(r)
        c = r['direction']
        if (k,c) not in missing or int(r['windows'])!=sizes[k[2]] or int(r['quiet'])!=quiet[k]:
            raise ValueError('unexpected direction')
        missing.remove((k,c))
        for label,field in [('at_2s','by_2s'),('at_5s','by_5s'),('at_9s','signed')]:
            failures = [i for i,d in enumerate(SIZES) if index[k,(c,d)][field]*10<9*sizes[k[2]]]
            j = max(failures,default=-1)+1
            if r[label]!=('' if j==len(SIZES) else str(SIZES[j])):
                raise ValueError('incorrect sustained level')
    if missing:
        raise ValueError('incomplete empirical response summary')
    return m['windows']


if __name__=='__main__':
    print('Verified dose comparisons',verify())
