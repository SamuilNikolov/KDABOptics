"""Rebuild full-circuit false responses and directional sensitivity for memory policies."""
import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import dose_report, local_replay, memory_controls, memory_trial, rapid_report
from .dose_trial import GRID, CONDITIONS, DELAYS, DIRECTIONS
from .memory_scale import ADAPTIVE, METHODS
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table

EXTRA = ('calibrated','relaxed','added')
SOURCES = ('controls','direction')


def circuits(root,folder,dest):
    plan,tasks,refs = memory_controls.design(root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('different circuit plan')
    def check(spec,rows):
        memory_controls.validate(spec,rows,refs)
    blocks = list(local_replay.collect(folder,tasks,check))
    data = [dict(spec,**r) for spec,rows in blocks for r in rows]
    summary = list(rapid_report.controls(data))
    totals = defaultdict(lambda:dict.fromkeys(EXTRA,0))
    for r in data:
        if r['policy'] in ADAPTIVE:
            for s in ('all',r['actor']):
                group = totals[s,r['condition'],r['policy']]
                for k in EXTRA:
                    group[k] += r[k]
    for r in summary:
        if r['policy'] in ADAPTIVE:
            r.update(totals[r['scope'],r['condition'],r['policy']])
    table(dest/'summary.csv',summary)
    table(dest/'circuits.csv',data)
    return dict(plan=plan,results=identifier(blocks),comparisons=len(data),
                formatter=digest(Path(rapid_report.__file__)))


def panel(group,method,peak):
    signed = dose_report.matrices(group,method)['signed']
    gained = (signed & ~peak).sum(axis=0)
    lost = (~signed & peak).sum(axis=0)
    for j,r in enumerate(dose_report.panel(group,method)):
        yield dict(r,gained=int(gained[j]),lost=int(lost[j]))


def summaries(group,condition,delay):
    peak = dose_report.matrices(group,'peak')['signed']
    for m in METHODS:
        arm = dict(condition=condition,delay_ms=delay,scope='all',method=m)
        rows = list(panel(group,m,peak))
        levels = []
        for d in DIRECTIONS:
            series = [r for r in rows if r['direction']==d]
            levels.append(dict(arm,direction=d,windows=len(group),quiet=series[0]['quiet'],
                               at_2s=dose_report.level(series,'by_2s'),
                               at_5s=dose_report.level(series,'by_5s'),
                               at_9s=dose_report.level(series,'signed')))
        yield [dict(arm,**r) for r in rows],levels


def directions(root,folder,dest):
    plan,tasks,refs = memory_trial.design(root)
    if read(folder/'plan.json')!=plan:
        raise ValueError('different direction plan')
    keys = list(local_replay.task_keys(plan,tasks))
    local_replay.inventory(folder,keys,False)
    stats,levels,hashes = [],[],{}
    # Group at most 320 blocks in memory. Names retain the original job order.
    for c,h in product(CONDITIONS,DELAYS):
        group = []
        for name,key in keys:
            spec = key['spec']
            if (spec['condition'],spec['delay_ms'])!=(c,h):
                continue
            obj = read(folder/'jobs'/name)
            def check(s,r):
                memory_trial.validate(s,r,refs)
            row = local_replay.verify(obj,key,check)
            hashes[name] = obj['hash']
            old = memory_trial.reference(spec,refs)
            old['methods'].update(row['methods'])
            group.append(old)
        if len(group)!=320:
            raise ValueError('incomplete paired group')
        for summary,response in summaries(group,c,h):
            stats.extend(summary)
            levels.extend(response)
    if len(hashes)!=len(tasks):
        raise ValueError('incomplete study')
    table(dest/'summary.csv',stats)
    table(dest/'levels.csv',levels)
    return dict(plan=plan,results=identifier(hashes),comparisons=len(tasks)*len(GRID)*len(ADAPTIVE),
                formatter=digest(Path(dose_report.__file__)))


def publish(source,root,folder,out):
    if out.exists():
        raise FileExistsError(out)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        info = (circuits if source=='controls' else directions)(root,folder,dest)
        hashes = {}
        for path in sorted(dest.glob('*.csv')):
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(info,report=digest(Path(__file__)),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=SOURCES)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.root,a.folder,a.publish)
