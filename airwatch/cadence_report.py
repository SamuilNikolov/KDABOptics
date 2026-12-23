"""Validate campaign blocks, keeping non-decisions and lost identities in denominators."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .cadence_campaign import CASES,RATES,schedule
from .recordings import read
from .reserve_protocol import identifier,digest,write_once
from .score import table


def verify_block(obj,key):
    rows = obj['rows']
    if obj['key']!=key or obj['hash']!=identifier(rows):
        raise ValueError('unexpected block or checksum')
    expected = [(h,k) for h in dict.fromkeys((key['hz'],5)) for k in CASES]
    if [(r['setting'],r['case']) for r in rows]!=expected:
        raise ValueError('partial or reordered arms')
    for r in rows:
        if r['hz']!=key['hz'] or r['sign']!=(-1)**key['seed']:
            raise ValueError('different rate or sign')
        if not 0<=r['usable']<=r['matched_packets']<=r['linked']:
            raise ValueError('inconsistent evidence counts')
        for field in ('alert_s','uncorrected_s','gap_s','recovery_s'):
            if r[field] is not None and not 0<=r[field]<9:
                raise ValueError('out of window')
        if r['alert_s'] is not None and (not r['usable'] or r['uncorrected_s'] is None):
            raise ValueError('guarded response without evidence')
    return rows


def collect(folder,partial=False):
    plan = read(folder/'plan.json')
    if plan['cases']!=list(CASES) or plan['rates']!=list(RATES) or len(plan['clips'])!=24:
        raise ValueError('unexpected design')
    for name,h in plan['clips'].items():
        if digest(folder/(name+'.json'))!=h:
            raise ValueError('changed optical input')
    tag = identifier(plan)
    blocks = []
    tasks = list(schedule(plan['clips'],plan['repeats']))
    for j,(seed,clip,hz) in enumerate(tasks):
        file = folder/'jobs'/f'{j:05d}.json'
        if not file.is_file():
            if partial:
                break
            raise ValueError('campaign not finished')
        expected = dict(plan=tag,seed=seed,clip=clip,hz=hz)
        weather,phase,actor = clip.rsplit('_',2)
        group = verify_block(read(file),expected)
        blocks.extend(dict(clip=clip,weather=weather,phase=phase,actor=actor,seed=seed,**r) for r in group)
    if not partial and len(list((folder/'jobs').glob('*.json')))!=len(tasks):
        raise ValueError('unexpected output inventory')
    return blocks


def aggregate(rows):
    result = dict(windows=len(rows),prior=sum(bool(r['prior']) for r in rows),
                  no_evidence=sum(not r['usable'] for r in rows))
    for k in ('pre_alarm','wrong_link','unverified_link','late_alarm'):
        result[k] = sum(r[k]>0 for r in rows)
    for k in ('alert_s','uncorrected_s','gap_s','error_m','recovery_s'):
        values = [r[k] for r in rows if r[k] is not None]
        result[k+'_n'] = len(values)
        for q in (50,95):
            result[k+'_p'+str(q)] = round(float(np.percentile(values,q)),5) if values else None
    return result


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        for scope in ('all',r['weather'],r['phase'],r['actor']):
            groups[scope,r['hz'],r['setting'],r['case']].append(r)
    for (scope,hz,setting,case),values in sorted(groups.items()):
        yield dict(scope=scope,hz=hz,setting=setting,case=case,**aggregate(values))


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    rows = collect(folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp)/'audit'
        work.mkdir()
        table(work/'summary.csv',list(summarize(rows)))
        for p in work.glob('*.csv'):
            p.write_bytes(p.read_bytes().replace(b'\r\n',b'\n'))
        write_once(work/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(rows),
                   code=digest(Path(__file__)),lf_tables={p.name:digest(p) for p in work.glob('*.csv')}))
        work.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.folder,args.publish)
    else:
        sampled = collect(args.folder,partial=True)
        print('Completed windows',len(sampled))
        for r in summarize(sampled):
            if r['scope']=='all' and r['case'] in ('noisy','side25'):
                print(r['hz'],r['setting'],r['case'],r['windows'],'unusable',r['no_evidence'],
                      'responses',r['alert_s_n'],'delay',r['alert_s_p50'])
