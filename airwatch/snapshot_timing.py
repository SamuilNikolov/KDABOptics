"""Count timing fields in a local historical snapshot. Never export individual rows."""
import argparse
from collections import Counter
import gzip
import json
from math import isfinite
from pathlib import Path


def number(n):
    return type(n) in (float,int) and isfinite(n)


def inventory(snapshot):
    if not number(snapshot.get('now')) or not isinstance(snapshot.get('aircraft'),list):
        raise ValueError('missing snapshot epoch or rows')
    counts=Counter()
    for row in snapshot['aircraft']:
        counts['rows']+=1
        if not (number(row.get('lat')) and number(row.get('lon'))
                and abs(row['lat'])<=90 and abs(row['lon'])<=180):
            counts['without_position']+=1
            continue
        counts['positions']+=1
        age=row.get('seen_pos')
        if not number(age) or age<0:
            counts['missing_or_invalid']+=1
        elif age==0:
            counts['zero']+=1
        elif age<=.8:
            counts['positive_through_800ms']+=1
        else:
            counts['above_800ms']+=1
    return {k:counts[k] for k in ('rows','without_position','positions','missing_or_invalid',
                                  'zero','positive_through_800ms','above_800ms')}


def read(path):
    with path.open('rb') as f:
        compressed=f.read(2)==b'\x1f\x8b'
    with (gzip.open(path,'rt',encoding='utf8') if compressed else path.open(encoding='utf8')) as f:
        return inventory(json.load(f))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot',type=Path)
    print(json.dumps(read(p.parse_args().snapshot)))
