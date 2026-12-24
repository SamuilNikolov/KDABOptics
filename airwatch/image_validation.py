"""Locked 1 Hz optical tests on new timing seeds with noisy or absent timestamps."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
from statistics import mean,stdev

from flight import Fleet
from .freshness_trials import clips,draw
from .image_trials import replay,evaluate
from .latency_witness import observe,transform

PROFILES = ('original','precise','moderate','sparse','shared')
SIZES = (15,25,40)
GATES = ('motion','level','scaled','strong')
METRICS = ('control','matched','correct','within5','selective','selective5')


def run_clip(scene,name,seed):
    for p in PROFILES:
        start,raw,repeats,witness = observe(scene,seed,name,'precise' if p=='original' else p)
        mode = 'original' if p=='original' else 'smooth'
        corrected = transform(scene,raw,witness,mode,(25,50),start)
        clean = replay(scene,start,corrected,repeats,0,False)
        for size in SIZES:
            if size!=25:
                adjusted = transform(scene,raw,witness,mode,(size,50),start)
                adjusted = {i:(f,{size:pts[25],-size:pts[-25]}) for i,(f,pts) in adjusted.items()}
            else:
                adjusted = corrected
            for s in (size,-size):
                original = replay(scene,start,adjusted,repeats,s,False)
                paired = replay(scene,start,adjusted,repeats,s,True)
                if original.get('motion')!=paired.get('motion'):
                    raise RuntimeError('motion input changed')
                for r in evaluate(clean,original,paired,s):
                    if r['method'] in GATES:
                        yield p,s,r


def block(source,seed,fleet):
    results = defaultdict(list)
    for name in sorted(clips()):
        scene = draw(name,seed,source,fleet)
        for p,s,r in run_clip(scene,name,seed):
            results[p,s,r['method']].append(r)
    for (p,s,m),rows in sorted(results.items()):
        yield dict(seed=seed,profile=p,shift=s,method=m,n=len(rows),
                   **{k:sum(int(r[k]) for r in rows) for k in METRICS})


def write(dest,rows):
    with dest.open('x',newline='',encoding='utf8') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def summary(folder,first,count):
    groups = defaultdict(list)
    for seed in range(first,first+count):
        with (folder/f'{seed}.csv').open(encoding='utf8') as f:
            records = list(csv.DictReader(f))
        data = {(r['profile'],int(r['shift']),r['method']):r for r in records}
        if len(data)!=len(PROFILES)*2*len(SIZES)*len(GATES) or len(data)!=len(records):
            raise ValueError('wrong study layout')
        for p in PROFILES:
            for s in SIZES:
                for m in GATES:
                    a,b = data[p,s,m],data[p,-s,m]
                    if (a['control']!=b['control'] or any(int(r['seed'])!=seed or
                            int(r['n'])!=len(clips()) for r in (a,b))):
                        raise ValueError('unpaired block')
                    groups[p,s,m].append({k:int(a[k])+(int(b[k]) if k!='control' else 0) for k in METRICS})
    for (p,s,m),rows in groups.items():
        result = dict(profile=p,size=s,method=m,controls=count*len(clips()),shifted=2*count*len(clips()))
        result.update({k:sum(r[k] for r in rows) for k in METRICS})
        # Prespecified scaled-vs-level comparison within every timing block.
        baseline = groups[p,s,'level']
        differences = [100.*(a['selective5']-b['selective5'])/(2*len(clips()))
                       for a,b in zip(rows,baseline,strict=True)]
        yield dict(result,delta_vs_level_pp=round(mean(differences),4),
                   delta_mcse_pp=round(stdev(differences)/count**.5,4) if count>1 else '')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--first',type=int,default=640000)
    p.add_argument('--count',type=int,default=16)
    p.add_argument('--report',type=Path)
    a = p.parse_args()
    if not 1<=a.count<=64:
        p.error('choose 1 to 64 seed blocks')
    if a.report:
        write(a.report,list(summary(a.folder,a.first,a.count)))
    else:
        a.folder.mkdir(exist_ok=False)
        fleet = Fleet()
        for seed in range(a.first,a.first+a.count):
            write(a.folder/f'{seed}.csv',list(block(a.source,seed,fleet)))
            print('Completed',seed,flush=True)
