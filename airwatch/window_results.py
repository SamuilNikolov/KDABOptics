"""Paired changes in false indications and accurate responses at fixed time budgets."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

import numpy as np

from .receiver_results import save
from .revision_trials import clips
from .twin_results import counts,paired_delta,read as twin_read
from .twin_trials import START,COUNT,CASES
from .twin_window import HOLDS,RADII
from .window_trials import manifest


def read(folder,count=COUNT):
    if not 2<=count<=COUNT or json.loads((folder/'design.json').read_text())!=manifest():
        raise ValueError('invalid run or batch count')
    for seed in range(START,START+count):
        expected = {(case,mode,name) for case in CASES for mode in HOLDS for name in clips('test')}
        for r in json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes())):
            expected.remove((r['case'],r['mode'],r['name']))
            if (r['seed']!=seed or set(r['arms'])!={'0','1','-1'} or
                    set(r['support'])!=set(r['arms']) or not 0<=r['direct']<=r['n']<=16):
                raise ValueError('bad outcome')
            yield r
        if expected:
            raise ValueError('missing paired condition')


def score(row,bound):
    # Withholding a control cannot rescue a contaminated pair.
    base = counts(row)
    def supported(key):
        value = row['support'][key]
        return bound is None or value is not None and value<=bound
    arms = {k:e if k=='0' or supported(k) else None for k,e in row['arms'].items()}
    result = counts(dict(row,arms=arms))
    result.update(false=int(base['false'] and supported('0')),
                  lost_sign=base['signed']-result['signed'],
                  lost_accurate=base['first']-result['first'],
                  flagged_false=base['false']-int(base['false'] and supported('0')),
                  old_repeat=row['old_repeat'],skips=row['skips'])
    return result


def summary(rows,previous):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(int)))
    def add(case,mode,bound,seed,result):
        for k,v in result.items():
            groups[case,mode,bound][k][seed] += v
    for r in previous:
        if r['mode']=='prefer':
            add(r['case'],'prefer',None,r['seed'],counts(r))
    for r in rows:
        for bound in (None,*RADII):
            add(r['case'],r['mode'],bound,r['seed'],score(r,bound))
    n = len(clips('test'))
    for case in CASES:
        base = groups[case,'prefer',None]
        if not base or set(base['controls'].values())!={n}:
            raise ValueError('missing reference')
        for mode in HOLDS:
            for bound in (None,*RADII):
                group = groups[case,mode,bound]
                if not group or set(group['controls'].values())!={n}:
                    raise ValueError('incomplete study')
                result = dict(case=case,mode=mode,hold_s=HOLDS[mode],
                              radius_s='off' if bound is None else bound,
                              seeds=len(group['controls']))
                result.update({k:sum(v.values()) for k,v in group.items()})
                for key in ('false','paired_first','paired_later','within6'):
                    mean,se = paired_delta(group[key],base[key],n if key=='false' else 2*n)
                    result[key+'_pp'] = mean
                    result[key+'_se_pp'] = se
                yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('twins',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,summary(read(a.folder),twin_read(a.twins)))
