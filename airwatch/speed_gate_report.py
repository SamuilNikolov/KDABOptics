"""Paired evaluation of adaptive displacement corrections on whole timing blocks."""
import argparse
from itertools import islice
from pathlib import Path

from .forward_report import summarize,estimates as fixed
from .forward_run import BLOCK,read
from .receiver_results import save
from .speed_gate import estimates,load


def evaluate(folder,start,stop,spec):
    if start<0 or start%BLOCK or stop%BLOCK or stop-start<2*BLOCK:
        raise ValueError('expected at least two complete balanced blocks')
    def methods(x):
        reference = fixed(x)
        return {**{k:reference[k] for k in ('raw','combined','blend')},**estimates(x,spec)}
    # Within each complete block, size and offset follow an identical pattern.
    source = ((i-start,a) for i,a in islice(read(folder,stop),start,stop))
    for r in summarize(source,stop-start,methods):
        yield dict(first=start,stop=stop,**r)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--stop',type=int,required=True)
    p.add_argument('--model',type=Path)
    p.add_argument('--compact',action='store_true',help='only pooled sizes and the 25 m benchmark')
    args = p.parse_args()
    rows = evaluate(args.folder,args.start,args.stop,load(args.model) if args.model else load())
    save(args.out,(r for r in rows if not args.compact or r['size'] in ('all',25)))
