"""Disjoint accounting of outcomes from published exploratory aggregate tables."""
import argparse
import csv
from itertools import product
from pathlib import Path
import sys

from . import coherence_check as check


def partition(counts,total):
    check.check_counts(counts,total)
    parts = dict(absent=counts['absent'],screened=counts['abstained'],
                 failed_checks=counts['released']-counts['retained'],
                 control_also_fired=counts['retained']-counts['paired'],
                 outside5=counts['paired']-counts['within5'],within5=counts['within5'])
    if sum(parts.values())!=total or min(parts.values())<0:
        raise ValueError('outcomes incomplete')
    return parts


def study(folder):
    # Deliberately use only the fixed exploratory exports.
    with (folder/'coherence_explore.csv').open(encoding='utf8') as f:
        primary = list(csv.DictReader(f))
    with (folder/'coherence_camera_explore.csv').open(encoding='utf8') as f:
        camera = list(csv.DictReader(f))
    if check.verify(primary,camera)!=50:
        raise ValueError('expected all exploratory blocks')
    lookup = check.index(camera,('case','horizon_s','group','arm','metric'))
    for case,group,arm,method in product(check.CASES,('all',*check.SIZES,*check.ANGLES),
                                         check.ARMS[1:],check.LEARNED):
        keys = (case,'0.0',group)
        control = lookup[(*keys,'control','released')]
        n = int(control['total'])
        counts = {metric:int(lookup[(*keys,arm,metric)][method])
                  for metric in (*check.PROGRESS,*check.SUCCESS)}
        yield dict(case=case,group=group,arm=arm,method=method,total=n,
                   false_control=int(control[method]),**partition(counts,n))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    rows = list(study(p.parse_args().folder))
    writer = csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
