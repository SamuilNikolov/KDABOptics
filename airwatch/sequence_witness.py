"""Independent delayed timestamps crossed with optical sequence evidence at 1 Hz."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness_trials import draw
from .late_trials import design,dispatch,OFFSETS
from .sequence_data import replay,names
from .sequence_eval import collect,decide,first,outcome,paired,median,write_csv
from .sequence_fit import load
from .sequence_policy import Decision
from .transfer_model import load as first_model
from .transfer_stream import DEFAULT

START,COUNT = 769000,36
SHIFTS = (0,25,-25)
CLOCKS = ('declared','eager')
CASES = ('stable','step','recovery','noisy','sparse','mispaired','shared','reference_jump')
METHODS = ('joint','first','twice','first_revision','history','history_twice','history_revision','invariant')


def generate(cache,seed):
    fleet = Fleet()
    for name in names('test'):
        scene = draw(name,seed,cache,fleet)
        repeats = np.zeros(len(scene[7]),bool)
        for p,onset,_,base,_,events in design(scene,name,seed):
            if p not in CASES:
                continue
            stored = {}
            for clock in CLOCKS:
                samples = {}
                for e in dispatch(events,clock):
                    if e.epoch is None or e.released>scene[2][0]['t']+16.:
                        continue
                    i = int(e.report.key)
                    f,points = base[i]
                    samples[i] = replace(f,t=e.epoch,arrival=e.released),points
                key = tuple((i,f,tuple(states[s] for s in SHIFTS)) for i,(f,states) in samples.items())
                if key not in stored:
                    flags = {}
                    rows = replay(scene,onset,samples,repeats,SHIFTS,flags)
                    stored[key] = rows,flags
                rows,flags = stored[key]
                yield dict(seed=seed,clip=name,profile=p,clock=clock,rows=rows,flags=flags)


def write(cache,out,start=START):
    out.mkdir(parents=True,exist_ok=True)
    for seed in range(start,start+COUNT):
        dest = out/f'{seed}.gz'
        if dest.exists():
            continue
        temp = dest.with_suffix('.part')
        with gzip.open(temp,'wt',encoding='utf8',compresslevel=2) as f:
            for r in generate(cache,seed):
                f.write(json.dumps(r,separators=(',',':'),allow_nan=False)+'\n')
        temp.rename(dest)
        print(seed,flush=True)


def read(folder,clock,flags,start=START):
    expected = {(name,p) for name in names('test') for p in CASES}
    for seed in range(start,start+COUNT):
        seen = set()
        with gzip.open(folder/f'{seed}.gz','rt',encoding='utf8') as f:
            for line in f:
                r = json.loads(line)
                if r['clock']!=clock:
                    continue
                key = r['clip'],r['profile']
                if r['seed']!=seed or key not in expected or key in seen:
                    raise ValueError('unexpected record')
                seen.add(key)
                if list(map(int,r['rows']))!=list(SHIFTS):
                    raise ValueError('unexpected ordering')
                for k,seq in r['rows'].items():
                    values = r['flags'].get(k,[])
                    if len(values)!=len(seq):
                        raise ValueError('missing camera rule')
                    flags.extend(values)
                yield r
        if seen!=expected:
            raise ValueError('missing observation')


def results(folder,clock,model,nets,cuts):
    flags = []
    data = collect(read(folder,clock,flags))
    out = decide(data,model,nets,cuts)
    choice = first(data.idx,np.array(flags),len(data.shifts))
    rule = Decision(np.asarray(flags),data.x[:,1])
    out['joint'] = outcome(data,choice,choice,'joint',rule)
    return (data.seeds,data.profiles,data.types,data.shifts),out


def report(folder,models,cuts):
    nets = load(models)
    base = first_model(DEFAULT)['continuous']
    all_data = [results(folder,k,base,nets,cuts) for k in CLOCKS]
    if not all(np.array_equal(a,b) for a,b in zip(all_data[0][0],all_data[1][0])):
        raise ValueError('different histories')
    seeds,profiles,_,shifts = all_data[0][0]
    delta = np.array(OFFSETS)[(seeds//3)%3]
    for case in CASES:
        for offset in ('all',*OFFSETS):
            mask = (profiles==case) & (shifts!=0.)
            if offset!='all':
                mask &= delta==offset
            for method in METHODS:
                orig = all_data[0][1][method]
                for clock,(_,out) in zip(CLOCKS,all_data):
                    a = out[method]
                    row = dict(profile=case,offset=offset,method=method,clock=clock,
                               controls=int(mask.sum())//2,n=int(mask.sum()))
                    for k in ('false','responded','wrong_link','wrong_revision','signed','within5','corrected','ahead','behind'):
                        row[k] = int(a[k][mask].sum())//(2 if k=='false' else 1)
                    row['delay_p50'] = median(a['delay'][mask])
                    row['extra_p50'] = median(a['extra'][mask])
                    for k in ('corrected','signed','false'):
                        row[k+'_pp'],row[k+'_se'] = paired(a[k][mask].astype(float),
                                                          orig[k][mask].astype(float),seeds[mask])
                    yield row


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--cache',type=Path)
    cli.add_argument('--start',type=int,default=START)
    cli.add_argument('--models',type=Path)
    cli.add_argument('--cuts',type=Path)
    cli.add_argument('--report',type=Path)
    args = cli.parse_args()
    if args.cache:
        write(args.cache,args.folder,args.start)
    if args.report:
        if args.start!=START:
            cli.error('the primary report uses the original split')
        if not (args.models and args.cuts):
            cli.error('report requires trained models and frozen cuts')
        cuts = json.loads(args.cuts.read_text(encoding='utf8'))
        write_csv(args.report,list(report(args.folder,args.models,cuts)))
    elif not args.cache:
        cli.error('supply --cache or --report')
