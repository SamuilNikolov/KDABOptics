"""Freeze matched inputs for downstream discrepancy studies on NativePair811 clips."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from . import native_pair_audit as native
from .cadence_campaign import END
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .track_audit import associate
from .weather_fleet import verify_clock


def prepare(scene,frames,edge):
    rec,actor,truth = scene
    verify_clock(rec.scene,frames)
    if (rec.lenses[0].w!=edge or len(frames)!=540 or rec.fps!=30
            or any(o['model']!=o['visual_model'] for f in frames for o in f['observations'])):
        raise ValueError('expected 18 s of native unassisted visual output')
    # No target filtering. All competing observations must remain in the clip.
    start = frames[0]['t']
    # Decimal time serialization can place the 16.0 s boundary a few ns early.
    selected = [f for f in frames if f['t']<start+END-1.e-6]
    if len(selected)!=round(END*rec.fps):
        raise ValueError('unexpected exposure inventory')
    optical = [dict(t=f['t'],observations=f['observations']) for f in selected]
    _,links = associate(rec,actor,truth,selected)
    refs = {(r['frame'],r['track']):r['reference'] for r in links}
    targets = [[refs[f['frame'],o['track']] for o in f['observations']] for f in selected]
    return dict(actor=actor,weather='WX_Heavy',eye=rec.lenses[0].eye.tolist(),
                optical=optical,targets=targets,source=identifier(frames))


def materialize(groups,source,folder,plan):
    records = {}
    arms = {}
    signatures = {}
    for case,group in groups:
        actor,phase,coat = case
        if set(group)!=set(native.ARMS):
            raise ValueError('incomplete matched case')
        for (edge,method),(scene,frames) in group.items():
            name = native.name(actor,phase,coat,edge)+'_'+method
            if name in records:
                raise ValueError('duplicate optical arm')
            data = prepare(scene,frames,edge)
            clock = identifier([f['t'] for f in data['optical']])
            arm = dict(actor=actor,phase=phase,coat=coat,width=edge,method=method)
            sig = clock,tuple(data['eye'])
            if data['actor']!=actor or signatures.setdefault((actor,phase),sig)!=sig:
                raise ValueError('different aircraft, clock or optical origin')
            data.update(phase=phase)
            path = folder/(name+'.json')
            write_once(path,data)
            records[name] = digest(path)
            arms[name] = dict(arm,clock=clock)
        print(*case,len(records),flush=True)
    if len(records)!=80 or len(signatures)!=4:
        raise ValueError('incomplete native collection')
    receipt = read(source/'complete.json')
    if receipt['data']['plan']!=identifier(plan) or identifier(receipt['data'])!=receipt['sha256']:
        raise ValueError('unexpected source receipt')
    write_once(folder/'plan.json',dict(experiment='native_inputs843',source=receipt['sha256'],
               source_plan=identifier(plan),code=digest(Path(__file__)),clips=records,arms=arms))


def build(source,dest):
    if dest.exists():
        raise FileExistsError(dest)
    plan = native.bind(source)
    with TemporaryDirectory(dir=dest.parent) as temp:
        work = Path(temp)/'inputs'
        work.mkdir()
        materialize(native.recordings(source,plan),source,work,plan)
        work.rename(dest)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('dest',type=Path)
    args = p.parse_args()
    build(args.source,args.dest)
