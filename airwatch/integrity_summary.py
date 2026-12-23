"""Summarize whole event windows and nominal coverage without treating frames as flights."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path

from .integrity_study import percentile,scenarios,STARTS
from .recordings import read
from .reserve_protocol import digest,write_once
from .score import table


def load(folder,name):
    path = folder/name
    if read(folder/'receipt.json')['results'][name]!=digest(path):
        raise ValueError('changed replay')
    with path.open(encoding='utf8') as f:
        return list(csv.DictReader(f))


def describe(group):
    row = dict(windows=len(group))
    for key in ('observed','linked','wrong_link','unique','history','contested','pair_link'):
        row[key] = sum(int(r[key])>0 for r in group)
    for k in ('set_mismatch','identity_conflict','angular_mismatch','conditional_range_mismatch',
              'ambiguity','report_gap','pair_identity_conflict','pair_set_mismatch'):
        values = [float(r[k+'_s']) for r in group if r[k+'_s']]
        row[k] = len(values)
        row[k+'_delay50_s'] = percentile(values,50)
    errors = [float(r['error_m']) for r in group if r['error_m'] and
              (r['change']=='radial' or r['angular_mismatch_s'])]
    row.update(quantified=len(errors),median_window_error_m=percentile(errors,50),
               p95_window_error_m=percentile(errors,95))
    return row


def summarize(rows):
    groups = defaultdict(list)
    seen = set()
    for r in rows:
        key = tuple(r[k] for k in ('group','actor','phase','start','mode','change','offset_m'))
        if key in seen:
            raise ValueError('duplicate trial')
        seen.add(key)
        d = float(r['range_m'])
        band = 'under1500' if d<1500 else '1500to2300' if d<2300 else '2300plus'
        for scope in ('all',band,r['phase'],r['group'],r['actor']):
            groups[r['mode'],r['change'],abs(int(r['offset_m'])),scope].append(r)
    if len(seen)!=24*len(STARTS)*2*len(list(scenarios())):
        raise ValueError('incomplete study')
    for (mode,axis,size,scope),group in sorted(groups.items()):
        yield dict(mode=mode,change=axis,magnitude_m=size,scope=scope,**describe(group))


def baseline(rows):
    groups = defaultdict(list)
    for r in rows:
        for scope in ('all',r['phase'],r['group'],r['actor'],r['ref']):
            groups[r['role'],scope].append(r)
    for (role,scope),g in sorted(groups.items()):
        row = dict(role=role,scope=scope,projected=len(g))
        for k in ('linked','wrong','observed','model_match'):
            row[k] = sum(r[k]=='True' for r in g)
        row['model_wrong'] = sum(r['model_match']=='False' for r in g)
        for name in ('angle_deg','horizontal_m','height_m','range_m','heading_deg','pitch_deg','roll_deg',
                     'ground_speed_mps','vertical_speed_mps','step_ms'):
            v = [abs(float(r[name])) for r in g if r[name]]
            row[name+'_n'] = len(v)
            for p in (50,95):
                row[name+'_p'+str(p)] = percentile(v,p)
        yield row


def publish(folder,out):
    trials = list(summarize(load(folder,'trials.csv')))
    base = list(baseline(load(folder,'baseline.csv')))
    out.mkdir()
    table(out/'events.csv',trials)
    table(out/'baseline.csv',base)
    for path in out.glob('*.csv'):
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
    write_once(out/'manifest.json',dict(receipt=read(folder/'receipt.json'),
               summary=digest(Path(__file__)),lf_tables={p.name:digest(p) for p in out.glob('*.csv')}))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    publish(args.input,args.output)
