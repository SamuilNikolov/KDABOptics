"""Check chord measurements, matched rates and every published subtotal offline."""
from itertools import product
from math import isfinite

from .check_archive import METRICS
from .check_delivery import archive,check_panels,partitions

POSITIONS = ('noisy','radial150','reverse150','east25','up10','delay')
CASES = ('nominal','side2','side5','climb2','climb5','speed10','radial10','course5')
INTERVALS = (5,10,20)
METHODS = ('ray','span','span10','span20','segment','free','rate_ray','rate_span')
POINTS = ('ray','span','rate_ray','rate_span')
STATUS = ('verified','absent','unknown','wrong')
METRICS_KEYS = ('truth','amount','error','matched','reference')
COUNTS = ('windows','clips',*STATUS,'raw','flag','control','paired','detected_accurate','common',
          'both','gain','loss',*(k+'_n' for k in METRICS_KEYS))


def reconcile(data,plan):
    if (plan['experiment']!='chord880' or plan['split']!='development' or plan['repeats']!=12
            or plan['window']!=1. or plan['index']!=73 or tuple(plan['methods'])!=METHODS
            or tuple(plan['cases'])!=CASES or tuple(plan['positions'])!=POSITIONS
            or tuple(plan['intervals'])!=INTERVALS):
        raise ValueError('unexpected velocity design')
    parts = partitions(plan['clips'])
    sizes = {k:n for part in parts for k,n in part.items()}
    sizes['all'] = len(plan['clips'])
    keys = set(product(sizes,POSITIONS,CASES,INTERVALS,METHODS))
    index = {}
    for row in data:
        s,p,c,n,k = row['scope'],row['position'],row['case'],int(row['intervals']),row['method']
        key = s,p,c,n,k
        if key not in keys:
            raise ValueError('unknown velocity comparison')
        keys.remove(key)
        a = {f:int(row[f]) for f in COUNTS}
        total,v = a['windows'],a['verified']
        if (min(a.values())<0 or a['clips']!=sizes[s] or total!=12*sizes[s]
                or sum(a[f] for f in STATUS)!=total or not a['flag']<=a['raw']<=a['flag']+a['wrong']+a['unknown']
                or max(a['control'],a['flag'])>v or not a['detected_accurate']<=a['paired']<=min(a['flag'],a['control'])
                or a['paired']<a['flag']+a['control']-v or a['truth_n']!=total or a['amount_n']!=v
                or a['error_n']!=(v if k in POINTS else 0) or a['detected_accurate']>a['error_n']
                or c=='nominal' and (a['control']+a['flag']!=v or a['paired'])):
            raise ValueError('invalid exposure, response or attribution')
        for f in METRICS_KEYS:
            x,y = row[f+'_p50'],row[f+'_p95']
            if a[f+'_n']:
                if not 0<=float(x)<=float(y) or not isfinite(float(y)):
                    raise ValueError('invalid velocity magnitude')
            elif x not in (None,'') or y not in (None,''):
                raise ValueError('missing denominator')
        index[key] = a
    if keys:
        raise ValueError('missing comparisons')
    check_panels(index,parts,COUNTS)
    for (s,p,c,n,k),a in index.items():
        b = index[s,p,'nominal',n,k]
        if any(a[f]!=b[f] for f in (*STATUS,'control','common','matched_n','reference_n')):
            raise ValueError('velocity change selected its own support')
        fields = ('common','both','gain','loss','matched_n','reference_n')
        if k not in ('ray','span'):
            if any(a[f] for f in fields):
                raise ValueError('no matched derivative for this arm')
            continue
        d = index[s,p,c,n,'rate_'+k]
        shared = a['common']
        both,gain,loss = a['both'],a['gain'],a['loss']
        if (a['matched_n']!=a['reference_n'] or a['matched_n']!=d['verified']
                or d['verified']>a['verified'] or k=='ray' and d['verified']!=a['verified']
                or not a['control']+d['control']-a['verified']<=shared<=min(a['control'],d['control'])
                or both+gain+loss>shared or not both+gain<=a['paired']<=both+gain+a['control']-shared
                or not both+loss<=d['paired']<=both+loss+d['control']-shared):
            raise ValueError('unreconciled matched comparison')
    return sum(v['windows'] for key,v in index.items() if key[0]=='all')


def verify(root=METRICS):
    manifest,data = archive(root,'chord_880')
    total = reconcile(data,manifest['plan'])
    if total!=331776 or total!=manifest['windows'] or manifest['threshold_mps']!=2.:
        raise ValueError('incomplete velocity experiment')
    return total


if __name__=='__main__':
    print(verify(),'velocity comparisons verified')
