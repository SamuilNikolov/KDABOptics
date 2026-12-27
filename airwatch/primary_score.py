"""Compare one-subject pilots on the same sparse frames of six private replays."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

from .footage_score import LABELS,negative,score


def evaluate(clip,records):
    if clip=='accra':
        counts = negative(records)['negative']
        return dict(positives=0,localized=0,miss=0,unmatched=0,negatives=counts['frames'],
                    false_frames=counts['frames_with_rows'],false_boxes=counts['unmatched'])
    counts = sum(score(records,LABELS[clip]).values(),Counter())
    return dict(positives=counts['frames'],localized=counts['localized'],miss=counts['miss'],
                unmatched=counts['unmatched'],negatives=0,false_frames=0,false_boxes=0)


def verify(rows,stats):
    if (stats['stride']!=3 or stats['sampled']!=len(rows) or
            [row['frame'] for row in rows]!=list(range(0,stats['frames'],3)) or
            sum(len(row['detections']) for row in rows)!=sum(stats['rows'].values())):
        raise ValueError('incomplete or misaligned replay')
    return (stats['sha256'],stats['dimensions'],[row['pts_s'] for row in rows])


def study(folder):
    for clip in (*LABELS,'accra'):
        reference = None
        for model in ('sky','treeline','pan','primary'):
            file = folder/f'{clip}-{model}'
            with file.with_suffix('.jsonl').open(encoding='utf8') as source:
                rows = list(map(json.loads,source))
            # PowerShell Tee-Object can save UTF-16. json.loads handles BOMs.
            stats = json.loads((folder/f'{clip}-{model}-stats.json').read_bytes())
            key = verify(rows,stats)
            if reference is not None and reference!=key:
                raise ValueError('mismatched footage or timestamps')
            reference = key
            if model=='primary' and any(len(r['detections'])>1 for r in rows):
                raise ValueError('expected at most one proposal')
            for limit in ((1,) if model=='primary' else (3,1)):
                counts = evaluate(clip,(dict(r,detections=r['detections'][:limit]) for r in rows))
                yield dict(clip=clip,model=model,limit=limit,**counts,sampled=len(rows),
                           elapsed_s=round(stats['elapsed_s'],3))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    rows = list(study(p.parse_args().folder))
    writer = csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
