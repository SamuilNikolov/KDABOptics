"""Audit the development sensitivity to persistent angular uncertainty."""
from itertools import product

from .check_angle import METHODS
from .check_archive import METRICS,read,rows,verify_files
from .check_pass import N,PROFILES,CASES,inventory,counts,quantitative


def paired(ref,row,n):
    for name in ('signed','raw','prompt_accurate'):
        g,l = int(row[name+'_gained']),int(row[name+'_lost'])
        a,b = int(row[name]),int(ref[name])
        if (not 0<=g<=min(a,n-b) or not 0<=l<=min(b,n-a) or a-b!=g-l
                or g and name=='raw' or row['method']=='joint5' and (g or l)):
            raise ValueError('unpaired detection changes')
    later,lost = int(row['later']),int(row['lost_by_2s'])
    if (not 0<=later<=int(row['raw']) or not 0<=lost<=later+int(row['raw_lost'])
            or row['method']=='joint5' and (later or lost)):
        raise ValueError('inconsistent first times')


def audit(folder):
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    if (plan['experiment']!='angle888' or plan['split']!='development'
            or plan['thresholds']!=dict(zip(METHODS,(0.,.03,.06,.09),strict=True))):
        raise ValueError('unexpected design')
    inventory(rows(folder/'stations.csv'))
    table = rows(folder/'summary.csv')
    by = {(r['family'],r['profile'],int(r['delay_ms']),r['axis'],int(r['size']),r['method']):r for r in table}
    if len(table)!=len(by) or len(by)!=len(N)*len(PROFILES)*2*len(CASES)*len(METHODS):
        raise ValueError('missing comparisons')
    total = 0
    for f,p,h,(axis,size) in product(N,PROFILES,(0,200),CASES):
        ref = by[f,p,h,axis,size,'joint5']
        prev = ref
        for m in METHODS:
            r = by[f,p,h,axis,size,m]
            a = counts(r,N[f])
            quantitative(r)
            paired(ref,r,N[f])
            ctrl = by[f,p,h,'control',0,m]
            if (int(prev['raw'])<a['raw'] or int(prev['quiet'])>a['quiet']
                    or any(ctrl[k]!=r[k] for k in ('early','quiet'))
                    or by[f,p,0,axis,size,m]['early']!=r['early']):
                raise ValueError('changed support or control')
            prev = r
            total += N[f]
    if total!=manifest['comparisons'] or total!=1784320:
        raise ValueError('incorrect comparison total')
    return total


if __name__=='__main__':
    print('Verified development comparisons',audit(METRICS/'angle_888'))
