"""Check the eight incremental screens against archived candidate decisions."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import time

import numpy as np

from . import return_pair
from .cycle_results import rules
from .rebound import FEATURES,POLICIES
from .rebound_cache import schema,unpack
from .rebound_trials import META,SETS,decode
from .return_stream import Screens


def compare(folder,until):
    wall = time.monotonic()
    if json.loads((folder/'Fits/schema.json').read_text())!=schema():
        raise ValueError('incompatible histories')
    role,start,_ = SETS['test']
    monitor = Screens()
    counts = dict.fromkeys((*monitor.cuts,'guard','rescue'),0)
    durations = []
    histories = mismatches = 0
    for i in range(start,start+6):
        if (time.time()>=until or (folder/'STOP').exists() or (folder.parent/'STOP').exists()):
            raise InterruptedError('audit stopped')
        arms = decode(folder/f'{i}.gz',i,role)
        ns,rows = unpack(folder/'Fits'/f'{i}.gz',i,role)
        x = rows[:,len(META):].reshape(-1,len(POLICIES),len(FEATURES)).astype(float)
        bank = return_pair.branches(x,monitor.spec['weights'],monitor.base)
        values = dict(camera=bank['camera'],margin=bank['union'],contrast=bank['learned'],
                      **return_pair.combine(bank,monitor.pair['scales']))
        for name,(passed,d) in rules(bank,monitor.cuts).items():
            if name in ('guard','rescue'):
                values[name] = passed,d
        offset = 0
        for arm,n in zip(arms,ns,strict=True):
            monitor.sent.clear()
            monitor.history.clear()
            hits = {}
            for row in arm:
                before = monitor.evaluated
                tick = time.perf_counter()
                out = monitor.push(row[len(META):],row[0])
                if monitor.evaluated>before:
                    durations.append(1000.*(time.perf_counter()-tick))
                for r in out:
                    if r['method'] in hits:
                        raise ValueError('duplicate early response')
                    hits[r['method']] = r
            for key,(s,d) in values.items():
                idx = np.flatnonzero(s[offset:offset+n]>monitor.cuts.get(key,.5))
                if len(idx):
                    j = offset+idx[0]
                    counts[key] += 1
                    if (key not in hits or abs(hits[key]['decision_s']-rows[j,0])>1.e-5
                            or abs(hits[key]['along_m']-d[j])>1.e-6):
                        mismatches += 1
                elif key in hits:
                    mismatches += 1
            histories += 1
            offset += int(n)
        if offset!=len(rows):
            raise ValueError('incomplete fit archive')
    return dict(histories=histories,prefixes=len(durations),expected=counts,mismatches=mismatches,
                ms_p50_p95_p99=np.percentile(durations,[50,95,99]).tolist(),
                elapsed_s=time.monotonic()-wall)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    report = compare(a.folder,a.until.timestamp())
    print(json.dumps(report,allow_nan=False))
    if report['mismatches']:
        raise SystemExit(1)
