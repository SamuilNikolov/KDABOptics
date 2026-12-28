"""Validate fixed denominators and report useful 1 Hz sensitivity comparisons."""
import csv
from pathlib import Path


def validate(rows):
    seen=set()
    expected=set()
    per_fit={}
    per_scene={}
    for row in rows:
        shot,sky,take,profile,method,aged,mode=(row[k] for k in
            ('shot','sky','take','profile','method','aged','mode'))
        base=shot,sky,take,profile
        key=(*base,method,aged,mode)
        if key in seen:
            raise ValueError('duplicate row')
        seen.add(key)
        expected.update((*base,m,a,k) for m in ('anchor','guard') for a in ('0','1')
                        for k in ('point','unknown','either','ms050','ms200'))
        def n(k):
            x=int(row[k])
            if x<0:
                raise ValueError('negative count')
            return x
        support=tuple(n(k) for k in ('primary','no_pair','ambiguous','unique'))
        if sum(support[1:])!=support[0] or per_scene.setdefault(base,support)!=support:
            raise ValueError('pairing counts')
        counts=tuple(n(k) for k in ('queries','solved','wrong_queries','trials','scored','suspect'))
        q,solved,wrong,trials,scored,suspect=counts
        if (q!=131 or trials!=256 or not wrong<=solved<=q or not suspect<=scored<=trials
                or per_fit.setdefault((base,method),counts)!=counts):
            raise ValueError('support changed with timing assumptions')
        if sum(n(k) for k in ('alerts','resolved_clear','unresolved'))!=scored:
            raise ValueError('control partition')
        if not (n('all_within_10m')<=n('midpoint_within_10m')<=scored-suspect and
                n('covers_shift')<=scored and n('wrong_direction')<=2*scored):
            raise ValueError('accuracy counts')
        for side in ('ahead','behind'):
            hits=n(side+'_hits')
            if hits>scored-suspect or hits+n(side+'_unresolved')>scored:
                raise ValueError('invalid signed count')
        if mode=='point' and (n('unresolved') or float(row['sum_width_m'])!=0.):
            raise ValueError('point has nonzero width')
    if not seen or seen!=expected:
        raise ValueError('missing or unexpected treatment')
    return len(seen)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    with p.parse_args().csv.open(encoding='utf8',newline='') as file:
        print(validate(csv.DictReader(file)),'rows checked')
