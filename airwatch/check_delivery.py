"""Reconcile matched arrival-time comparisons and first response attribution offline."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json

from .check_archive import METRICS,read,rows,verify_files

PROFILES = ('prompt','bursty','slow')
HOLDS = (65,150,250,500,800)
CASES = ('noisy','delay','side10','side25','up10')
TRANSPORT = ('reports_released','report_late','report_reordered','frames_released','frame_late',
             'frame_reordered','early','control_alarm')
COUNTS = ('windows','clips','no_evidence','usable_checks','unverified','wrong','gaps','measured',
          'censored','raw','raw_in_time','unsupported','rejected_in_time','delivered','delivered_quiet',
          'within_2s','within_5s','vs250_both','vs250_gained','vs250_lost',*TRANSPORT)


def archive(root,study):
    folder = root/study
    verify_files(folder)
    source = read(root/'cadence_836'/'manifest.json')['plan']
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    encoded = json.dumps(source,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if (plan['source']!=sha256(encoded).hexdigest() or len(plan['clips'])!=24
            or plan['clips']!=source['clips'] or plan['hz']!=5):
        raise ValueError('unexpected camera plan')
    return manifest,rows(folder/'summary.csv')


def partitions(clips):
    return tuple(Counter(name.rsplit('_',2)[i] for name in clips) for i in range(3))


def check_panels(index,parts,fields):
    for (scope,*arm),counts in index.items():
        if scope!='all':
            continue
        for group in parts:
            for field in fields:
                if sum(index[(s,*arm)][field] for s in group)!=counts[field]:
                    raise ValueError(f'unreconciled subgroup totals for {field}')


def reconcile(data,clips,repeats):
    parts = partitions(clips)
    sizes = dict(all=len(clips))
    for part in parts:
        sizes.update(part)
    keys = set(product(sizes,PROFILES,HOLDS,CASES))
    index = {}
    transport,frames = {},{}
    for row in data:
        s,p,h,c = row['scope'],row['profile'],int(row['hold_ms']),row['case']
        key = s,p,h,c
        if key not in keys:
            raise ValueError('unexpected delivery comparison')
        keys.remove(key)
        values = {k:int(row[k]) for k in COUNTS}
        index[key] = values
        n = values['windows']
        if (values['clips']!=sizes[s] or n!=sizes[s]*repeats or min(values.values())<0
                or values['reports_released']+values['report_late']!=80*n
                or values['report_reordered']>values['reports_released']
                or values['frame_reordered']>values['frames_released']):
            raise ValueError('inconsistent delivery inventory')
        signature = tuple(values[k] for k in TRANSPORT)
        count = values['frames_released']+values['frame_late']
        if transport.setdefault((s,p,h),signature)!=signature or frames.setdefault(s,count)!=count:
            raise ValueError('transport or prehistory changed across paired cases')
        d = values['delivered']
        if (values['raw']!=values['measured']+values['unsupported']
                or values['raw_in_time']!=d+values['rejected_in_time']
                or values['rejected_in_time']>values['unsupported']
                or values['measured']!=d+values['censored']
                or values['raw']>n or values['no_evidence']+values['measured']>n
                or values['usable_checks']<n-values['no_evidence']
                or not 0<=values['within_2s']<=values['within_5s']<=d
                or not max(0,d-values['control_alarm'])<=values['delivered_quiet']<=min(d,n-values['control_alarm'])
                or c=='noisy' and (values['delivered_quiet'] or not
                    max(values['early'],values['raw'])<=values['control_alarm']<=values['early']+values['raw'])):
            raise ValueError('invalid credited or withheld response counts')
        if (d!=int(row['consumer_s_n']) or d!=int(row['wait_s_n'])
                or values['vs250_both']!=int(row['vs250_gain_s_n'])):
            raise ValueError('wrong delay denominator')
        if d and not (h/1000.-1.e-5<=float(row['wait_s_p50'])<=float(row['wait_s_p95'])<=h/1000.+.01001):
            raise ValueError('decision made outside wait budget')
    if keys:
        raise ValueError('incomplete delivery panels')
    total = 0
    for (s,p,h,c),v in index.items():
        ref = index[s,p,250,c]
        if (v['delivered']!=v['vs250_both']+v['vs250_gained'] or
                ref['delivered']!=v['vs250_both']+v['vs250_lost'] or
                h==250 and v['vs250_both']!=v['delivered']):
            raise ValueError('incorrect paired response counts')
        if h>HOLDS[0]:
            prev = index[s,p,HOLDS[HOLDS.index(h)-1],c]
            if any(v[k]<prev[k] for k in ('reports_released','frames_released')):
                raise ValueError('wider wait lost measurements')
        if s=='all':
            total += v['windows']
    check_panels(index,parts,COUNTS)
    return total


def verify(root=METRICS):
    manifest,data = archive(root,'delivery_841')
    plan = manifest['plan']
    if (plan['repeats']!=6 or plan['tick_s']!=.01 or tuple(plan['profiles'])!=PROFILES
            or tuple(plan['holds'])!=HOLDS or tuple(plan['cases'])!=CASES):
        raise ValueError('unexpected transport design')
    n = reconcile(data,plan['clips'],plan['repeats'])
    if n!=10800 or n!=manifest['windows']:
        raise ValueError('incorrect delivery window count')
    return n


if __name__=='__main__':
    print('Verified delivery windows',verify())
