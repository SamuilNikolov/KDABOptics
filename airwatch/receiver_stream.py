"""Compare an independently received position epoch with a 1 Hz camera and API stream."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import lines,seconds
from .epoch_bias import reader
from .epoch_demo import load,CLIPS,CASES
from .late_stream import Join
from .ray_change import RayChange
from .receiver_clock import ReceiverClock,POLICIES,INGRESS
from .witness_stream import demo_tape


class ReceiverJoin(Join):
    def __init__(self,target,policy='strict',delay=.012,tolerance=.080,wire=.003):
        super().__init__(target,'hybrid')
        self.clock = ReceiverClock(policy,delay,tolerance,wire)

    def ingest_tag(self,key,row,now):
        ingress = row.get('ingress_s')
        self.clock.tag(key,seconds(row['position_t']),now,
                       None if ingress is None else seconds(ingress))

    def summary(self):
        return dict(policy=self.clock.policy,counts=dict(self.clock.counts),
                    pending=len(self.clock.pending))


def example(label,case,fault='normal'):
    """Provide a timing-only companion stream, with deterministic local receipt."""
    if fault not in ('normal','queue','clock','shared'):
        raise ValueError('unknown demonstration')
    item = load(label)
    keys = {}
    out = []
    for event in demo_tape(item,case):
        if event['kind']!='report':
            out.append(event)
            continue
        row = dict(event['data'])
        t = row['t']
        epoch = row.pop('matched_position_t')
        if t not in keys:
            keys[t] = f'position-{len(keys)}'
            affected = t>=item['start_s']
            capture = t-row['seen_pos'] if fault=='shared' and affected else epoch
            stamp = capture-(.35 if fault=='clock' and affected else 0.)
            lag = .012+(.35 if fault=='queue' and affected else 0.)
            out.append(dict(kind='position_tag',arrival_s=capture+lag,
                            data=dict(id='DEMO',position_key=keys[t],position_t=stamp,
                                      ingress_s=capture+.003)))
        row['position_key'] = keys[t]
        out.append(dict(event,data=row))
    out.append(dict(kind='tick',arrival_s=item['end_s']))
    return sorted((e for e in out if e['arrival_s']<=item['end_s']),
                  key=lambda e:(e['arrival_s'],e['kind']=='tick'))


def demo(policy,fault,delay=.012,tolerance=.080,wire=.003):
    for label in CLIPS:
        for case in ('hidden','cancellation','combined'):
            adapter = ReceiverJoin('DEMO',policy,delay,tolerance,wire)
            stream = reader('DEMO')
            results = list(stream.run(adapter.run(example(label,case,fault))))
            found = next((r for r in results if r['image_checked']),None)
            yield dict(clip=label,case=case,imposed_m=CASES[case][1],policy=policy,fault=fault,
                       first_m=round(found['change']['estimate_m'],2) if found else None,
                       forwarded=adapter.clock.counts['emitted'],withheld=adapter.clock.counts['withheld'])


def inspect_rays(target,stream,paths=False):
    monitor = reader(target)
    if paths:
        from .ray_path import PathMonitor
        from .ray_path_model import Models
        monitor.monitor = PathMonitor(Models.load())
    else:
        monitor.monitor = RayChange()
    yield from monitor.run(stream)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--policy',choices=POLICIES+INGRESS,default='strict')
    p.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--joined',action='store_true')
    p.add_argument('--ray-checks',action='store_true',help='include experimental projected ray tests')
    p.add_argument('--path-checks',action='store_true',help='also test camera motion against integrated velocity')
    p.add_argument('--demo',action='store_true')
    p.add_argument('--example',nargs=2,metavar=('CLIP','CASE'))
    p.add_argument('--fault',choices=('normal','queue','clock','shared'),default='normal')
    p.add_argument('--wire-ms',type=float,default=3.)
    p.add_argument('--delivery-ms',type=float,default=12.)
    p.add_argument('--tolerance-ms',type=float,default=80.)
    args = p.parse_args()
    if (args.ray_checks or args.path_checks) and (args.demo or args.example or args.joined):
        p.error('ray and path checks apply to the camera analysis of an input event stream')
    if args.demo:
        for r in demo(args.policy,args.fault,args.delivery_ms/1000.,
                      args.tolerance_ms/1000.,args.wire_ms/1000.):
            print(json.dumps(r,allow_nan=False))
    elif args.example:
        if args.example[0] not in CLIPS or args.example[1] not in CASES:
            p.error('unknown example')
        for e in example(*args.example,args.fault):
            print(json.dumps(e,allow_nan=False))
    else:
        if not args.id:
            p.error('expected target --id')
        join = ReceiverJoin(args.id,args.policy,args.delivery_ms/1000.,
                            args.tolerance_ms/1000.,args.wire_ms/1000.)
        with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as f:
            stream = join.run(lines(f))
            results = stream
            if args.ray_checks or args.path_checks:
                results = inspect_rays(args.id,stream,args.path_checks)
            elif not args.joined:
                results = reader(args.id).run(stream)
            for r in results:
                print(json.dumps(r,allow_nan=False),flush=True)
        print(json.dumps(join.summary()),file=sys.stderr)
