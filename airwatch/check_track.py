"""Validate the local 5 Hz adapter benchmark table without numerical dependencies."""
from collections import Counter
from itertools import product
import json
import math
from pathlib import Path
import re

from .check_archive import METRICS


def verify(path=METRICS/'track_861.jsonl'):
    data = [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines()]
    pending = set(product(('squall','diamond'),(('prompt',250),('bursty',250),('slow',250),('slow',800))))
    inputs,outputs = {},set()
    jobs = Counter()
    for r in data:
        scene,profile,hold = r['scene'],r['profile'],r['hold_ms']
        key = scene,(profile,hold)
        if key not in pending:
            raise ValueError('unexpected adapter run')
        pending.remove(key)
        if (r['target']!=('S04' if scene=='squall' else 'A') or r['repeat']!=3 or r['verified'] is not True
                or any(not re.fullmatch('[0-9a-f]{64}',r[k]) for k in ('input_hash','output_hash'))
                or inputs.setdefault((scene,profile),r['input_hash'])!=r['input_hash']
                or r['output_hash'] in outputs):
            raise ValueError('unexpected adapter provenance')
        outputs.add(r['output_hash'])
        counts = r['counts']
        n = counts['reports_released']
        if (n+counts.get('report_late',0)!=80 or n<=0 or counts['frames_released']<=0
                or any(type(x) is not int or x<0 for x in counts.values())
                or any(sum(r[k].values())!=n or any(type(x) is not int or x<0 for x in r[k].values())
                       for k in ('support','velocity','height'))
                or not 0<=r['scale_conflicts']<=r['velocity'].get('estimated',0)
                or not 0<=r['step_peaks']<=n):
            raise ValueError('inconsistent report counts')
        a,b,c = r['output_ms_p50_p95_p99']
        if not 0<=a<=b<=c<=r['elapsed_ms']<math.inf:
            raise ValueError('inconsistent benchmark timing')
        jobs[profile,hold] += n
    if (pending or len(set(inputs.values()))!=6 or jobs['slow',250]>=jobs['slow',800]
            or jobs['prompt',250]!=160):
        raise ValueError('missing adapter comparisons')
    return sum(jobs.values())


if __name__=='__main__':
    print('Verified adapter reports',verify())
