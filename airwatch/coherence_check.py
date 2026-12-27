"""Check the published aggregate denominators, method comparisons and strata."""
import argparse
import csv
from itertools import product
from pathlib import Path


SIZES = ('10m','15m','20m','25m','40m','60m')
ANGLES = ('below_10pct','10_to_15pct','at_least_15pct')
CASES = ('stable','step','recovery','burst','shared','dense','slow','small_bias','large_bias',
         'drift','jitter','state_age','coupled','clear','severe','mixed')
ARMS = ('control','forward','backward')
LEARNED = ('report','fusion')
RULES = ('original','bound','seconds',*LEARNED)
SUCCESS = ('retained','paired','within5')
PROGRESS = ('released','abstained','absent')


def index(rows,keys):
    result = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        if key in result:
            raise ValueError('duplicate comparison')
        result[key] = row
    return result


def check_counts(counts,total):
    if not total>=counts['released']>=counts['retained']>=counts['paired']>=counts['within5']>=0:
        raise ValueError('invalid nested counts')
    if sum(counts[k] for k in PROGRESS)!=total or min(counts.values())<0:
        raise ValueError('missing or double counted outcomes')


def verify(primary,camera):
    scores = index(primary,('case','horizon_s','method','arm','metric'))
    evidence = index(camera,('case','horizon_s','arm','group','metric'))
    if len(scores)!=1120 or len(evidence)!=4800:
        raise ValueError('incomplete comparison')
    blocks = int(next(iter(scores.values()))['blocks'])
    total = 180*blocks
    if blocks<=0:
        raise ValueError('empty comparison')
    for case,h,arm in product(CASES,('0.0','3.5'),ARMS):
        control = arm=='control'
        for method in RULES:
            last = total
            for metric in (('false',) if control else SUCCESS):
                row = scores[case,h,method,arm,metric]
                count = int(row['count'])
                if int(row['blocks'])!=blocks or int(row['total'])!=total or not 0<=count<=last:
                    raise ValueError('bad primary denominator or count')
                last = count
        for group in ('all',*SIZES,*ANGLES):
            by = {m:{} for m in LEARNED}
            expected = total if group=='all' else total//6 if group in SIZES else (
                total*3//5 if group==ANGLES[-1] else total//5)
            for metric in PROGRESS+(() if control else SUCCESS):
                row = evidence[case,h,arm,group,metric]
                if int(row['blocks'])!=blocks or int(row['total'])!=expected:
                    raise ValueError('unexpected stratum size')
                for m in LEARNED:
                    by[m][metric] = int(row[m])
                    if group=='all' and (metric in SUCCESS or (control and metric=='released')):
                        key = (case,h,m,arm,'false' if control else metric)
                        if by[m][metric]!=int(scores[key]['count']):
                            raise ValueError('paired score mismatch')
                left = int(row['report'])-int(row['report_only'])
                right = int(row['fusion'])-int(row['fusion_only'])
                if left!=right or not 0<=left<=min(int(row[m]) for m in LEARNED):
                    raise ValueError('discordant count mismatch')
                if group=='all':
                    for column in (*LEARNED,'report_only','fusion_only'):
                        for partition in (ANGLES,SIZES):
                            if sum(int(evidence[case,h,arm,g,metric][column]) for g in partition)!=int(row[column]):
                                raise ValueError('unsummed stratum')
            for counts in by.values():
                if control:
                    counts.update(dict.fromkeys(SUCCESS,0))
                check_counts(counts,expected)
    return blocks


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('primary',type=Path)
    p.add_argument('camera',type=Path)
    a = p.parse_args()
    with a.primary.open(encoding='utf8') as one,a.camera.open(encoding='utf8') as two:
        print('Verified paired blocks:',verify(csv.DictReader(one),csv.DictReader(two)))
