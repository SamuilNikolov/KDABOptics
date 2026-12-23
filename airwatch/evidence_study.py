"""Repeat the same optical windows with identity-free and temporal checks enabled."""
import argparse
from collections import defaultdict
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from .evidence import Cohort
from .integrity import Integrity
from .integrity_study import STARTS,DURATION,aligned,alter,pair_candidate,percentile
from .recordings import read
from .reserve_protocol import digest,write_once
from .score import table

CASES = dict(right=(4,6,8,10,25,100),up=(10,),radial=(50,100,150,250,500))
CONTROL = ('nominal','noisy','swap','common','converge','ramp','lag','gap','all_gap')


def evaluate(data):
    reports = aligned(data)
    target = data['target']
    eye = np.array(data['eye'])
    shots = data['samples']
    compare = Integrity()
    monitor = Cohort(reports[0])
    noise = np.random.default_rng(830).normal(0,3,(len(shots),3))
    for i,shot in enumerate(shots):
        if i in STARTS:
            other = pair_candidate(reports[i],target,eye)
            cases = [(k,0) for k in CONTROL]+[(k,n*sign) for k,values in CASES.items()
                                              for n,sign in product(values,(-1,1))]
            for key,m in cases:
                for cold in (True,False):
                    c = Integrity() if cold else deepcopy(compare)
                    group = Cohort(reports[0]) if cold else deepcopy(monitor)
                    flags = {}
                    for j in range(i,i+DURATION):
                        f = shots[j]
                        t,obs = f['t'],f['observations']
                        elapsed = t-shot['t']
                        feed = alter(key,m,reports[j],target,other,eye,elapsed,reports[j-1],noise[j])
                        begin = perf_counter()
                        checks,scene = c.frame(t,obs,feed)
                        out = group.step(t,obs,feed,checks)
                        ms = (perf_counter()-begin)*1000.
                        if key=='nominal':
                            flags.setdefault('cost',[]).append(ms)
                        if out['status'] in ('set_mismatch','all_unavailable','partial_unavailable'):
                            flags.setdefault(out['status'],elapsed)
                        if scene['status']=='set_mismatch':
                            flags.setdefault('old',elapsed)
                        jump = out.get('report_jumps',{}).get(target)
                        if jump:
                            flags.setdefault('jump',elapsed)
                            if key in CASES and not cold and abs(jump['onset_s']-shot['t'])<1.e-6:
                                flags['timed'] = elapsed
                                flags['error'] = abs(jump['magnitude_m']-abs(m))
                            if jump.get('radial_change_supported'):
                                flags.setdefault('supported',elapsed)
                                if key=='radial' and abs(jump['onset_s']-shot['t'])<1.e-6:
                                    flags['range_error'] = abs(jump['optical_range_change_m']-m)
                    yield dict(group=data['group'],phase=data['phase'],actor=data['actor'],
                               start=i,mode='cold' if cold else 'prior',change=key,magnitude_m=abs(m),signed_m=m,
                               **{k:flags.get(k) for k in ('set_mismatch','all_unavailable','partial_unavailable',
                                                      'old','jump','supported','timed','error','range_error')},
                               cost95_ms=percentile(flags.get('cost',[]),95))
        checks,_ = compare.frame(shot['t'],shot['observations'],reports[i])
        monitor.step(shot['t'],shot['observations'],reports[i],checks)


def aggregate(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r['mode'],r['change'],r['magnitude_m']].append(r)
    for (mode,key,m),items in sorted(groups.items()):
        row = dict(mode=mode,change=key,magnitude_m=m,windows=len(items))
        for x in ('old','set_mismatch','jump','timed','supported','all_unavailable','partial_unavailable',
                  'error','range_error','cost95_ms'):
            samples = [r[x] for r in items if r[x] is not None]
            row[x] = len(samples)
            row[x+'_median'] = percentile(samples,50)
            row[x+'_p95'] = percentile(samples,95)
        yield row


def run(folder,out):
    if out.exists():
        raise FileExistsError(out)
    meta = read(folder/'manifest.json')
    rows = []
    for name,checksum in sorted(meta['clips'].items()):
        if digest(folder/name)!=checksum:
            raise ValueError('modified input')
        rows.extend(evaluate(read(folder/name)))
        print(name,len(rows),flush=True)
    with TemporaryDirectory(dir=out.parent) as work:
        dest = Path(work)/'report'
        dest.mkdir()
        table(dest/'windows.csv',rows)
        table(dest/'summary.csv',list(aggregate(rows)))
        for p in dest.glob('*.csv'):
            p.write_bytes(p.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(inputs=digest(folder/'manifest.json'),
                   code={n:digest(Path(__file__).with_name(n+'.py'))
                         for n in ('integrity','integrity_study','evidence','evidence_study')},
                   lf_tables={f.name:digest(f) for f in dest.glob('*.csv')}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    run(a.data,a.out)
