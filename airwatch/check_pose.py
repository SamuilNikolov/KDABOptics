"""Offline checks of signed native pose summaries and matched sensor contrasts."""
from itertools import product

from .check_archive import METRICS,read,rows,verify_files

PARTS = [('DA42','DA62'),('landing','departure'),('stock','repeat','white','blue','red')]
WIDTHS = (1280,1920)
ANALYZERS = ('rank','guarded')
FIELDS = {'heading_deg':((5,10,20),(5,10)),'pitch_deg':((3,6,10),(3,5)),
          'roll_deg':((2,5,10),(2,5)),'range_m':((50,100,150),(50,100)),
          'height_m':((5,10,25),(5,10))}
COUNTS = ('windows','views','votes','verified_votes','unavailable','early','alerts','verified',
          'aligned','quiet','quiet_usable','error_n','paired','correct_sign','within_quarter')


def studies():
    return [(k,m,t,a) for k,(steps,limits) in FIELDS.items()
            for m,t,a in product(('level','change'),limits,(0,*steps))]


def contrast_arms():
    for m in ANALYZERS:
        yield '1280_to_1920_'+m,('all',1280,m),('all',1920,m)
    for w in WIDTHS:
        yield f'rank_to_guarded_{w}',('all',w,'rank'),('all',w,'guarded')
        for m,c in product(ANALYZERS,PARTS[2][1:]):
            yield f'stock_to_{c}_{w}_{m}',('stock',w,m),(c,w,m)


def intervention(r):
    return r['field'],r['method'],float(r['threshold']),float(r['amount'])


def reconcile(summary,pairs,repeats):
    sizes = {'all':20}
    for part in PARTS:
        sizes.update({s:20//len(part) for s in part})
    keys = set(product(sizes,WIDTHS,ANALYZERS,studies()))
    index = {}
    for r in summary:
        s,w,m = r['scope'],int(r['width']),r['analyzer']
        k = intervention(r)
        key = s,w,m,k
        if key not in keys:
            raise ValueError('extra or duplicate native summary')
        keys.remove(key)
        a = {f:int(r.get(f) or 0) for f in COUNTS}
        n = a['windows']
        if (a['views']!=sizes[s] or n!=a['views']*repeats or min(a.values())<0
                or int(r['trajectories'])!=(2 if sizes[s]==10 else 4)
                or not n-a['unavailable']<=a['verified_votes']<=a['votes']<=45*n
                or not a['within_quarter']<=a['correct_sign']<=a['paired']<=a['aligned']
                       <=a['verified']<=a['alerts']<=n
                or not a['paired']<=a['quiet_usable']<=a['quiet']<=n-a['early']
                or max(a['verified'],a['error_n'],a['quiet_usable'])>n-a['unavailable']):
            raise ValueError('inconsistent pose coverage')
        if k[-1] and (int(r['first_s_n'])!=a['paired'] or int(r['first_error_n'])!=a['paired']
                      or int(r['signed_estimate_n'])!=a['error_n']):
            raise ValueError('wrong pose error denominator')
        if not k[-1] and not max(a['early'],a['alerts'])<=n-a['quiet']<=a['early']+a['alerts']:
            raise ValueError('bad control overlap')
        index[key] = a
    if keys:
        raise ValueError('incomplete native summary')
    total = 0
    for (s,w,m,k),a in index.items():
        control = index[s,w,m,(*k[:3],0)]
        if any(a[f]!=control[f] for f in ('early','quiet')):
            raise ValueError('prehistory or control changed with injection')
        if s=='all':
            total += a['windows']
            for part in PARTS:
                if any(sum(index[g,w,m,k][f] for g in part)!=a[f] for f in COUNTS):
                    raise ValueError('unreconciled native totals')
    arms = {label:(a,b) for label,a,b in contrast_arms()}
    keys = set(product(arms,studies()))
    for r in pairs:
        label,k = r['comparison'],intervention(r)
        if (label,k) not in keys:
            raise ValueError('wrong contrast panel')
        keys.remove((label,k))
        a,b = [index[(*arm,k)] for arm in arms[label]]
        n,common = int(r['windows']),int(r['shared_usable'])
        if (n!=a['windows'] or n!=b['windows'] or not 0<=common<=min(a['quiet_usable'],b['quiet_usable'])
                or not max(0,a['error_n']+b['error_n']-n)<=int(r['error_b_minus_a_n'])<=min(a['error_n'],b['error_n'])):
            raise ValueError('invalid contrast coverage')
        for prefix,size in (('',n),('shared_',common)):
            x,y,both,neither = (int(r[prefix+f]) for f in ('a_only','b_only','both','neither'))
            if min(x,y,both,neither)<0 or x+y+both+neither!=size:
                raise ValueError('unreconciled contrast counts')
            for q,one in ((a,x),(b,y)):
                hits = q['correct_sign'] if k[-1] else n-q['quiet']
                if not both+one<=hits<=both+one+n-size:
                    raise ValueError('contrast differs from summary')
    if keys:
        raise ValueError('missing contrast panel')
    return total


def verify(root=METRICS):
    folder = root/'pose_843'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    p = manifest['plan']
    if (p['experiment']!='pose843' or p['split']!='development' or p['hz']!=5 or p['repeats']!=12
            or p['earlier']!=10 or p['recent']!=5 or p['angle_noise_deg']!=.25 or len(p['clips'])!=80):
        raise ValueError('unexpected native protocol')
    n = reconcile(rows(folder/'summary.csv'),rows(folder/'paired.csv'),p['repeats'])
    if n!=76800 or n!=manifest['windows']:
        raise ValueError('incorrect native window count')
    return n


if __name__=='__main__':
    print('Verified native pose comparisons',verify())
