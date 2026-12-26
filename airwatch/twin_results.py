"""Score dual capture policies against both individual clocks by timing seed."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

import numpy as np

from .receiver_results import save
from .revision_trials import clips
from .twin_clock import MODES
from .twin_trials import CASES,COUNT,START,manifest


def read(folder,count=COUNT):
    if not 2<=count<=COUNT or json.loads((folder/'design.json').read_text())!=manifest():
        raise ValueError('check study version and batch count')
    for seed in range(START,START+count):
        expected = {(c,name,m) for c in CASES for name in clips('test') for m in MODES}
        for r in json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes())):
            expected.remove((r['case'],r['name'],r['mode']))
            if (r['seed']!=seed or set(r['arms'])!={'0','1','-1'} or
                    not 0<=r['direct']<=r['n']<=16):
                raise ValueError('malformed observation')
            yield r
        if expected:
            raise ValueError('incomplete block')


def counts(r):
    arms = r['arms']
    false = int(arms['0'] is not None)
    out = dict(controls=1,shifted=2,false=false,used=r['n'],exact=r['direct'])
    for sign,side in [('1','ahead'),('-1','behind')]:
        event = arms[sign]
        if event is not None:
            early,verified,delay,value,last = event
            if not np.isfinite([delay,value,last]).all():
                raise ValueError('nonfinite measurement')
        eligible = event is not None and not early and verified and value*int(sign)>0.
        truth = 25*int(sign)
        hit = eligible and abs(value-truth)<=5.
        update = eligible and abs(last-truth)<=5.
        for key,ok in (('responses',event is not None),('signed',eligible),
                       ('first',hit),('later',update),('paired_first',hit and not false),
                       ('paired_later',update and not false),
                       ('within6',hit and not false and 0.<=delay<=6.)):
            out[key] = out.get(key,0)+int(ok)
        out[side] = int(hit and not false)
    return out


def paired_delta(a,b,denom):
    if set(a)!=set(b) or len(a)<2:
        raise ValueError('unpaired histories')
    pp = np.array([(a[s]-b[s])*100./denom for s in a])
    return round(float(pp.mean()),4),round(float(pp.std(ddof=1)/np.sqrt(len(pp))),4)


def summary(rows):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(int)))
    for r in rows:
        group = groups[r['case'],r['mode']]
        for key,value in counts(r).items():
            group[key][r['seed']] += value
    n = len(clips('test'))
    for case in CASES:
        for mode in MODES:
            group = groups[case,mode]
            totals = {k:sum(v.values()) for k,v in group.items()}
            if not group or set(group['controls'].values())!={n}:
                raise ValueError('incomplete evaluation')
            result = dict(case=case,mode=mode,seeds=len(group['controls']),**totals)
            for base in ('a','b'):
                for key in ('false','paired_first','paired_later'):
                    suffix = key+'_vs_'+base
                    mean,se = paired_delta(group[key],groups[case,base][key],n if key=='false' else 2*n)
                    result[suffix+'_pp'] = mean
                    result[suffix+'_se_pp'] = se
            yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,summary(read(a.folder)))
