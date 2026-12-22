"""Check cached classification against complete per-frame inference."""
import argparse
import csv
import json

from .material_trials import COATS
from .weather_data import ROOT


def unique(rows):
    result = {}
    for key,value in rows:
        if key in result:
            raise ValueError('duplicate exposure')
        result[key] = value
    if not result:
        raise ValueError('empty comparison')
    return result


def compare(matrix,direct,head):
    a = json.loads((matrix/'inputs.json').read_text(encoding='utf8'))
    b = json.loads((direct/'params.json').read_text(encoding='utf8'))
    if not (b['stepped'] and b['clock']=='grid' and b['hz']==30 and b['skew_ms']==2 and
            a['take']==b['take'] and a['sweep']==b['sweep'] and a['version']['detector']==b['weights']['sha256']
            and a['models'][head]==dict(head=b['outline']['sha256'],mask=b['segment']['sha256'])):
        raise ValueError('weights or timing configuration differ')
    with (matrix/'ticks.csv').open(encoding='utf8') as f:
        cache = unique(((r['actor'],r['phase'],float(r['tick']),c),r[c]) for r in csv.DictReader(f)
                       if r['head']==head and r['mode']==b['crop_mode'] for c in COATS)
    with (direct/'ticks.csv').open(encoding='utf8') as f:
        live = unique(((r['actor'],r['phase'],float(r['tick']),r['coat']),r['prediction'])
                      for r in csv.DictReader(f))
    if cache.keys()!=live.keys():
        raise ValueError('different sets of visible exposures')
    mismatches = sum(cache[k]!=label for k,label in live.items())
    if mismatches:
        raise ValueError(f'{mismatches} disagreements across {len(live)} visible exposures')
    return len(live)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('matrix')
    p.add_argument('direct')
    p.add_argument('head')
    a = p.parse_args()
    if not all(v.isidentifier() for v in vars(a).values()):
        p.error('use experiment identifiers')
    print(compare(ROOT/a.matrix,ROOT/a.direct,a.head),'identical labels or abstentions')
