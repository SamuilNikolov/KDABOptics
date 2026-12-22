"""Pair identical output formats across two source resolutions, downstream of scoring."""
import argparse
import csv

import numpy as np

from .capture_control import schedule,check,input_hashes,compare,paired_pose
from .recordings import read
from .score import table
from .sensor_delta import camera
from .weather_data import ROOT


def rows(folder,name):
    with (folder/name).open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def decision(row):
    data = dict(frame=int(row['frame']),candidate=row.get('candidate') or '')
    for k in ('found','correct','visual_identified','visual_correct'):
        raw = row.get(k,'')
        if raw not in ('True','False',''):
            raise ValueError('invalid boolean score')
        data[k] = raw=='True'
    for k in ('angle','range_pct','err_m','height','heading','pitch','roll'):
        if row.get(k):
            data[k] = float(row[k])
    if (data['found']!=('angle' in data) or (data['visual_identified'] and not data['found'])
            or (data['visual_correct'] and not data['visual_identified'])):
        raise ValueError('inconsistent score')
    return data


def load(folder,first,cube):
    captures = rows(folder,'capture.csv')
    frames = rows(folder,'decisions.csv')
    inputs = read(folder/'inputs.json')
    if len(captures)!=8 or len(frames)!=4320 or len(inputs)!=8:
        raise ValueError('expected eight complete captures')
    for order,(actor,phase,take,edge,args) in enumerate(schedule(first,cube),1):
        key = dict(actor=actor,phase=phase,take=take,edge=edge,order=order)
        capture = captures[order-1]
        series = frames[(order-1)*540:order*540]
        if (int(capture['cube'])!=cube or int(capture['moving_samples'])!=cube*2
                or any(r[k]!=str(v) for r in [capture,*series] for k,v in key.items())):
            raise ValueError('mismatched capture order')
        rec,settings,stats = check(args,edge)
        if (input_hashes(rec.path)!=inputs[args[0]]
                or any(float(capture[k])!=v for k,v in stats.items())):
            raise ValueError('changed source data or timing')
        del settings['cube'],settings['fleet_cube']
        yield key,rec,settings,capture,list(map(decision,series))


def contrast(a,b):
    key,rec,meta,stats,base = a
    other,trial,settings,new,updated = b
    if (key!=other or settings!=meta or not np.array_equal(rec.scene,trial.scene)
            or not np.allclose(camera(rec),camera(trial),atol=1e-6,rtol=0)):
        raise ValueError('source runs need matching times, settings and calibration')
    result = {**key,**compare(base,updated)}
    for side,s in [('base',stats),('other',new)]:
        for field in ('cube','moving_samples','delivery_fps','age_ms95','compute95_ms','over_budget'):
            result[side+'_'+field] = s[field]
    return result,[{**key,**v} for v in paired_pose(base,updated)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('base')
    p.add_argument('other')
    p.add_argument('--first',type=int,default=2)
    a = p.parse_args()
    if not all(x.isidentifier() for x in (a.name,a.base,a.other)):
        p.error('use local experiment names')
    folders = [ROOT/n for n in (a.base,a.other)]
    if read(folders[0]/'weights.json')!=read(folders[1]/'weights.json'):
        raise ValueError('model weights differ')
    comparisons,poses = [],[]
    runs = [load(folder,a.first,cube) for folder,cube in zip(folders,(1024,1120))]
    for left,right in zip(*runs,strict=True):
        result,details = contrast(left,right)
        comparisons.append(result)
        poses.extend(details)
        print(result['actor'],result['edge'],result['take'],result['base_correct'],result['other_correct'])
    out = ROOT/a.name
    out.mkdir(exist_ok=False)
    table(out/'paired.csv',comparisons)
    table(out/'pose.csv',poses)


if __name__=='__main__':
    main()
