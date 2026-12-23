"""Compare two serial repeats of each portable CPU backend against the earlier Windows runs."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

ORDER = ('cpu','opencv','opencv','cpu')
KEYS = ('A720','A1080','B1080','B720')
METRICS = ('inference','decode_and_infer')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verified(data,reference,backend):
    keys = ('manifest_sha256','source_plan','frames_per_clip','backend','providers','system',
            'machine','python','numpy','scipy','opencv','pyproj','onnxruntime')
    if (data['backend']!=backend or data['frames_per_clip']!=540 or set(data['results'])!=set(KEYS)
            or any(data[k]!=reference[k] for k in keys)):
        raise ValueError('different input or environment')
    for name,r in data['results'].items():
        baseline = reference['results'][name]
        if (not r['same_decoded_pixels'] or set(r)!=set(baseline)
                or any(r[k]!=v for k,v in baseline.items() if k not in METRICS)):
            raise ValueError('different decoded pixels or output comparison')
        for metric in METRICS:
            t = r[metric]
            if (not 0<=t['p50_ms']<=t['p95_ms'] or not isfinite(t['p95_ms'])
                    or not 0<=t['over_30hz']<=540):
                raise ValueError('invalid latency')
    return data['results']


def compare(runs,baseline):
    if len(runs)!=len(ORDER):
        raise ValueError('incomplete counterbalance')
    rows = []
    previous = None
    for j,((data,log),backend) in enumerate(zip(runs,ORDER,strict=True),1):
        start,end = (datetime.fromisoformat(log[k]) for k in ('start','end'))
        load = log['system_cpu_pct']
        if (start.tzinfo is None or end.tzinfo is None or end<=start or
                (previous is not None and previous>start) or
                not load or any(not 0<=v<=100 for v in load)):
            raise ValueError('invalid or overlapping run')
        previous = end
        for name,r in verified(data,baseline['runs'][backend],backend).items():
            record = dict(run=j,backend=backend,clip=name,frames=data['frames_per_clip'],
                          median_system_cpu_pct=median(load),changed_frames=r['changed_frames'])
            for metric in METRICS:
                record.update({metric+'_'+k:v for k,v in r[metric].items()})
            rows.append(record)
    return rows


def audit(source,baseline,out):
    if out.exists():
        raise FileExistsError(out)
    runs = [(read(source/f'{i}.json'),read(source/f'{i}_cpu.json')) for i in range(1,5)]
    rows = compare(runs,read(baseline))
    inputs = [source/f'{i}{suffix}.json' for i in range(1,5) for suffix in ('','_cpu')]
    with TemporaryDirectory(dir=out.parent) as temp:
        path = Path(temp)/'audit'
        path.mkdir()
        file = path/'repeats.csv'
        with file.open('w',encoding='utf8',newline='') as f:
            w = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        info = dict(inputs={p.name:digest(p) for p in inputs},reference=digest(baseline),
                    order=list(ORDER),code=digest(Path(__file__)),lf_tables={file.name:digest(file)})
        (path/'manifest.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8',newline='\n')
        path.rename(out)
    return rows


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('baseline',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    for r in audit(args.source,args.baseline,args.out):
        print(*(r[k] for k in ('run','backend','clip','median_system_cpu_pct','inference_p95_ms',
                               'decode_and_infer_p95_ms','decode_and_infer_over_30hz')))
