"""Validate first decisions, distances and endpoints on sequential linked rows."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import transient_stream as replay


def verify(root,m,folder):
    screen = replay.model.validate(json.loads(replay.model.MODEL.read_text()))
    spec = replay.band.validate(json.loads(replay.band.MODEL.read_text()))
    role,first,_ = m.SETS['test']
    start = len(m.anchor.META)
    latencies = []
    maximum = 0.
    claims = total = 0
    for seed in range(first,first+4):
        ns,raw = m.anchor.unpack(root/folder/f'{seed}.gz',seed,role)
        rows = raw[:,start:start+len(m.FIELDS)]
        idx,end,est = replay.band.predictions(rows,ns.astype(int),screen)
        lo,hi = replay.band.bounds(est,'direction',spec)
        offset = count = 0
        total += len(ns)
        for i,n in enumerate(ns):
            stream = replay.First(screen,spec)
            for j in range(offset,offset+int(n)):
                then = perf_counter()
                result = stream.push(rows[j])
                latencies.append(1000.*(perf_counter()-then))
                if result is not None:
                    if count>=len(idx) or idx[count]!=i or end[count]!=j:
                        raise ValueError('different first crossing')
                    expected = [est[count,1],lo[count],hi[count]]
                    actual = [result['estimate_m'],*result['interval_m']]
                    maximum = max(maximum,float(np.max(abs(np.subtract(actual,expected)))))
                    count += 1
                    break
            offset += int(n)
        if count!=len(idx) or maximum>1.e-5:
            raise ValueError('failed replay')
        claims += count
    return dict(panel=folder,first_seed=first,histories=total,issued=claims,
                max_delta_m=maximum,calls=len(latencies),p95_ms=float(np.percentile(latencies,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    a = p.parse_args()
    for study,name in ((replay.model.cross,'InterfaceCross'),(replay.model.stress,'TransientAge')):
        print(json.dumps(verify(a.root,study,name),allow_nan=False),flush=True)
