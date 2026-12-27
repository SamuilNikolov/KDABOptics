"""One-pass, bounded-memory summary of fully balanced forward timing blocks."""
import argparse
from collections import defaultdict
from itertools import islice
from pathlib import Path

import numpy as np

from . import forward_report as original
from . import forward_run as study
from . import speed_gate
from .receiver_results import save

CONFIRM = 23040
S = len(study.SIZES)
C = len(study.CASES)
V = len(study.VIEWS)
COUNTS = ('false','eligible','accurate','ahead','behind','sign_loss','gained','lost')


def completed(folder):
    """The caller must verify that the worker stopped before requesting its final count."""
    indices = sorted(int(p.stem) for p in folder.glob('??????.gz') if p.stem.isdecimal())
    if indices!=list(range(len(indices))):
        raise ValueError('missing or duplicate checkpoints')
    return len(indices),len(indices)//study.BLOCK*study.BLOCK


def groups(records,stop,batch_blocks):
    if (stop%study.BLOCK or stop<2*study.BLOCK or not 1<=batch_blocks<=32
            or study.BLOCK!=3*S or CONFIRM%study.BLOCK):
        raise ValueError('invalid number of complete blocks')
    stream = iter(records)
    for start in range(0,stop,study.BLOCK*batch_blocks):
        size = min(study.BLOCK*batch_blocks,stop-start)
        items = list(islice(stream,size))
        if len(items)!=size or any(i!=start+j or study.schedule(i)[1]!=study.SIZES[i%S]
                                   for j,(i,_) in enumerate(items)):
            raise ValueError('non-contiguous or unbalanced run')
        data = np.stack([v for _,v in items])
        if data.shape!=(size,*study.SHAPE) or not np.isfinite(data).all():
            raise ValueError('bad batch')
        yield start,data.reshape(size//study.BLOCK,3,S,*study.SHAPE)
    if next(stream,None) is not None:
        raise ValueError('more batches than requested')


def block_counts(data,spec):
    """Fold block number into the independent condition axis of the frozen scorer."""
    n = len(data)
    def methods(x):
        return {**original.estimates(x),**speed_gate.estimates(x,spec)}
    for h,horizon in enumerate((0.,3.5)):
        pooled = {}
        for j,size in enumerate(study.SIZES):
            # Three offsets and all views form the sample axis for a single size.
            block = data[:,:,j].transpose(1,2,0,3,4,5,6).reshape(3*V,n*C,*study.SHAPE[2:])
            values = dict(original.score(block,size,h,methods))
            for name,counts in values.items():
                counts['vs_combined'] = counts['accurate']-values['combined']['accurate']
                counts['vs_raw'] = counts['gained']-counts['lost']
                per = {k:v.reshape(n,C) for k,v in counts.items()}
                yield horizon,name,size,per
                if name not in pooled:
                    pooled[name] = {k:v.copy() for k,v in per.items()}
                else:
                    for k,v in per.items():
                        pooled[name][k] += v
        for name,per in pooled.items():
            yield horizon,name,'all',per


def summarize(records,stop,spec,*,batch_blocks=12,confirm=CONFIRM):
    if confirm<0 or confirm%study.BLOCK:
        raise ValueError('replication must start on a block boundary')
    starts = [0]
    if confirm and stop-confirm>=2*study.BLOCK:
        starts.append(confirm)
    totals = defaultdict(dict)
    for first,data in groups(records,stop,batch_blocks):
        for h,method,size,per in block_counts(data,spec):
            for begin in starts:
                skip = max(0,(begin-first)//study.BLOCK)
                if skip>=len(data):
                    continue
                target = totals[begin,h,method,size]
                target['blocks'] = target.get('blocks',0)+len(data)-skip
                for key,values in per.items():
                    block = values[skip:]
                    target[key] = target.get(key,0)+block.sum(0)
                    if key in ('vs_raw','vs_combined'):
                        sq = key+'_square'
                        target[sq] = target.get(sq,0)+(block**2).sum(0)
    for (begin,h,method,size),result in totals.items():
        blocks = result['blocks']
        if blocks*study.BLOCK!=stop-begin:
            raise ValueError('incomplete range')
        controls = 3*V*(S if size=='all' else 1)
        for j,case in enumerate(study.CASES):
            row = dict(first=begin,stop=stop,case=case,size=size,model=method,horizon_s=h,
                       blocks=blocks,n=2*controls*blocks,controls=controls*blocks)
            for k in COUNTS:
                row[k] = int(result[k][j])
            for k in ('vs_raw','vs_combined'):
                total = float(result[k][j])
                square = float(result[k+'_square'][j])
                se = np.sqrt(max(0.,square-total*total/blocks)/(blocks*(blocks-1)))
                prefix = '' if k=='vs_raw' else 'combined_'
                row[prefix+'pp'] = round(50.*total/(blocks*controls),5)
                row[prefix+'se_pp'] = round(50.*float(se)/controls,5)
            for k in ('error','signed_error'):
                row['mean_'+k+'_m'] = (round(float(result[k][j])/row['eligible'],4)
                                        if row['eligible'] else '')
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--stop',type=int,required=True,help='exclusive, multiple of 18')
    a = p.parse_args()
    if a.out.exists():
        p.error('use a fresh path')
    result = list(summarize(study.read(a.folder,a.stop),a.stop,speed_gate.load()))
    save(a.out,result)
    print(a.stop,len(result))
