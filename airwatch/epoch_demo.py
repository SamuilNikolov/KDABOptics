"""Reproduce selected synthetic 1 Hz timing cases without a private recording cache."""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from .epoch_bias import reader

ROOT = Path(__file__).resolve().parents[1]/'docs/examples/epoch'
CLIPS = {'airbus':('WX_ReserveLight_landing_A320neo',519),'diamond':('WX_Heavy_landing_DA62',521)}
CASES = {'clean':('cache',0),'shift':('cache',25),'hidden':('hidden',0),
         'cancellation':('hidden',25),'combined':('hidden',-25)}


def prepare(folder,dest):
    from flight import Fleet
    from sitegeo import llh
    from .epoch_trials import draw,conditions
    dest.mkdir(exist_ok=False)
    fleet = Fleet()
    for label,(name,seed) in CLIPS.items():
        scene = draw(name,seed,folder,fleet)
        recordings = {}
        for p,start,packets,repeats in conditions(scene,name,seed):
            for case,(profile,shift) in CASES.items():
                if p!=profile:
                    continue
                events = []
                for i,(f,states) in packets.items():
                    stamp = float(scene[7][i])
                    lon,lat,h = llh(states[shift]).tolist()
                    r = dict(t=stamp,seen_pos=round(stamp-f.t,1),id='DEMO',lon=lon,lat=lat,h=h,
                             velocity_enu_mps=list(f.speed))
                    events.append(dict(kind='report',arrival_s=f.arrival,data=r))
                    events.append(dict(kind='tick',arrival_s=f.due))
                    if repeats[i]:
                        events.append(dict(kind='report',arrival_s=f.arrival+.85,data=r))
                recordings[case] = events
        frames = [dict(kind='frame',arrival_s=t,data=f) for t,f in scene[5]]
        item = dict(frames=frames,streams=recordings,start_s=start,end_s=scene[2][0]['t']+16.,
                    synthetic=True)
        raw = json.dumps(item,allow_nan=False,separators=(',',':')).encode()
        (dest/(label+'.json.gz')).write_bytes(gzip.compress(raw,mtime=0))


def load(label):
    return json.loads(gzip.decompress((ROOT/(label+'.json.gz')).read_bytes()))


def events(item,case):
    data = item['frames']+item['streams'][case]
    return sorted((e for e in data if e['arrival_s']<=item['end_s']),
                  key=lambda e:(e['arrival_s'],e['kind']=='tick'))


def summary(label,item,case):
    records = list(reader('DEMO').run(events(item,case)))
    first = next((r for r in records if r['bias_checked']),None)
    return dict(clip=label,case=case,imposed_m=CASES[case][1],released=len(records),
                delay_s=round(first['decision_s']-item['start_s'],3) if first else None,
                conditional_estimate_m=round(first['change']['estimate_m'],2) if first else None,
                image_support=bool(first and first['image_checked']),
                finding=first['interpretation'] if first else 'no_accepted_step')


def benchmark(repeats):
    tapes = [events(load(label),case) for label in CLIPS for case in CASES]
    durations = []
    for rep in range(repeats+1):
        for tape in tapes:
            start = perf_counter()
            list(reader('DEMO').run(tape))
            if rep:
                durations.append((perf_counter()-start)*1000.)
    return dict(replays=len(durations),median_ms=round(median(durations),2),
                p95_ms=round(sorted(durations)[(95*len(durations)-1)//100],2))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepare',nargs=2,type=Path)
    p.add_argument('--clip',choices=CLIPS)
    p.add_argument('--case',choices=CASES)
    p.add_argument('--export',type=Path)
    p.add_argument('--benchmark',type=int,default=0)
    args = p.parse_args()
    if args.prepare:
        prepare(*args.prepare)
    elif args.benchmark>0:
        print(json.dumps(benchmark(args.benchmark)))
    else:
        if args.export and not (args.clip and args.case):
            p.error('select one clip and case to export')
        for name in ([args.clip] if args.clip else CLIPS):
            item = load(name)
            for case in ([args.case] if args.case else CASES):
                if args.export:
                    with args.export.open('x',encoding='utf8',newline='\n') as f:
                        for event in events(item,case):
                            f.write(json.dumps(event,allow_nan=False)+'\n')
                print(json.dumps(summary(name,item,case)))
