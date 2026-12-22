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
    if b.get('recheck') or b.get('confirmations') or b.get('clutter_check'):
        raise ValueError('screen does not include recovery or extra confirmation')
    if b.get('pair'):
        first,second = a['options']['first'],a['options']['second']
        a = a['base']
        mask,outline = b['pair']
        if (first!=[head,b['crop_mode']] or second[1]!='native' or
                a['models'][second[0]]!=dict(head=outline['sha256'],mask=mask['sha256'])):
            raise ValueError('paired models differ')
        with (matrix/'equal_ticks.csv').open(encoding='utf8') as f:
            cache = unique(((r['actor'],r['phase'],float(r['tick']),c),r[c]) for r in csv.DictReader(f)
                           if float(r['window_s'])==b['history'] for c in COATS)
    else:
        if b.get('history',1.2)!=1.2:
            raise ValueError('single-model screen uses 1.2 seconds')
        with (matrix/'ticks.csv').open(encoding='utf8') as f:
            cache = unique(((r['actor'],r['phase'],float(r['tick']),c),r[c]) for r in csv.DictReader(f)
                           if r['head']==head and r['mode']==b['crop_mode'] for c in COATS)
    if not (b['stepped'] and b['clock']=='grid' and b['hz']==30 and b['skew_ms']==2 and
            a['take']==b['take'] and a['sweep']==b['sweep'] and a['version']['detector']==b['weights']['sha256']
            and a['models'][head]==dict(head=b['outline']['sha256'],mask=b['segment']['sha256'])):
        raise ValueError('weights or timing configuration differ')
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
