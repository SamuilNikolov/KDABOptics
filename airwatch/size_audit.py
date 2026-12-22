"""Describe where recognition fails by projected width, using truth only after scoring."""
import argparse
import csv

import numpy as np

from .recordings import Recording,STORE,evaluation_labels,WORK
from .score import table


def audit(folder):
    with (folder/'frames.csv').open(encoding='utf8') as f:
        frames = {}
        for row in csv.DictReader(f):
            frames.setdefault(row['clip'],[]).append(row)
    with (folder/'summary.csv').open(encoding='utf8') as f:
        runs = list(csv.DictReader(f))
    out = []
    for r in runs:
        label = r['actor']
        if label not in ('DA42','DA62'):
            continue
        if not r['clip'].startswith(('WX_Heavy_','M4_','M6_','Coat_')) or '..' in r['clip']:
            raise ValueError('only development replays can be audited here')
        rec = Recording(STORE/r['clip'])
        truth = evaluation_labels(rec)
        rows = frames[r['clip'].replace('/','_')]
        ids = np.array([int(v['frame']) for v in rows])
        if (truth['model']!=label or len(ids)!=int(r['frames']) or
                not truth['visible'][ids].all() or np.any(np.diff(ids)<=0)):
            raise ValueError('recording and score mismatch')
        widths = truth['size'][ids,0]
        decisions = np.array([v['candidate'] if v['visual_identified']=='True' else '' for v in rows])
        found = np.array([v['found']=='True' for v in rows])
        edges = (0,80,100,120,140,180,240,np.inf)
        for low,high in zip(edges,edges[1:]):
            use = (widths>=low)&(widths<high)
            if not np.any(use):
                continue
            y = decisions[use]
            out.append(dict(run=folder.name,clip=r['clip'],actor=label,min_px=low,max_exclusive_px=high,
                            visible=len(y),found=int(found[use].sum()),answered=int((y!='').sum()),
                            correct=int((y==label).sum()),wrong_twin=int((y==('DA62' if label=='DA42' else 'DA42')).sum()),
                            wrong_other=int(((y!='')&(y!='DA62')&(y!='DA42')).sum())))
    if not out:
        raise ValueError('no Diamond clips')
    table(folder/'size_audit.csv',out)
    return out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('names',nargs='+')
    a = p.parse_args()
    for key in a.names:
        if not key.isidentifier():
            p.error('use the experiment name')
        rows = audit(WORK/'weather'/key)
        print(key,len(rows),'bins',sum(r['visible'] for r in rows),'visible frames')
