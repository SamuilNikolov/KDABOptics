"""Motion search benchmark. Count missed proposals before any network is involved."""
import argparse
from time import perf_counter
import cv2
import numpy as np
from .recordings import STORE,Recording,evaluation_labels
from .images import Sweep
from .score import table
from .weather_data import ROOT


def measure(p,stride):
    rec = Recording(p)
    truth = evaluation_labels(rec)
    channels = {k:Sweep(k) for k in ('basic','sensitive','persistent','timed')}
    rows = {k:[] for k in channels}
    last = -np.inf
    for i,frame in rec.frames(stride):
        t = rec.scene[i]
        if t<=last:
            continue
        last = t
        image = rec.crop(frame)
        for name,s in channels.items():
            start = perf_counter()
            layers = s.update(image,t)
            if layers is None or not truth['visible'][i]:
                continue
            points = s.peaks(layers[1],5,name!='basic')
            ms = (perf_counter()-start)*1000
            center = truth['center'][i]
            size = truth['size'][i,0]
            hits = [np.linalg.norm((a-center)*[1.,2.])/size<.23 for a in points]
            rows[name].append((bool(hits and hits[0]),any(hits),len(hits),ms))
    for name,values in rows.items():
        mat = np.asarray(values)
        yield dict(clip=p.parent.name,actor=truth['model'],sweep=name,n=len(values),
                   top1=int(mat[:,0].sum()),top5=int(mat[:,1].sum()),
                   proposals=mat[:,2].mean(),ms50=np.median(mat[:,3]),ms95=np.percentile(mat[:,3],95))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--groups',nargs='+',default=['WX_Dry_departure','WX_Rain_departure'])
    parser.add_argument('--stride',type=int,default=3)
    parser.add_argument('--name',default='search')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('provide a short experiment name')
    cv2.setNumThreads(1)
    ROOT.mkdir(exist_ok=True,parents=True)
    data = []
    for group in args.groups:
        for path in sorted(STORE.glob(group+'*/*/Live.mp4')):
            rows = list(measure(path.parent,args.stride))
            print(path.parent.name,rows[0]['n'],[r['top5'] for r in rows],flush=True)
            data.extend(rows)
            table(ROOT/(args.name+'.csv'),data)
    if not data:
        raise FileNotFoundError('no captures')
