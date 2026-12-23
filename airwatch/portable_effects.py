"""Reproduce detector differences on the original sensors, then score against simulated truth."""
import argparse
from pathlib import Path

import cv2

from .infer import Network
from .native_pair import bind
from .portable_pack import CASES
from .portable_replay import CLIPS,N,differences,snapshot
from .recordings import STORE,read
from .reserve_protocol import ROOT,NETWORKS,digest,identifier,write_once
from .reserve_run import commit,execute,verified
from .track_audit import reference_scene
from .weather_campaign import lock
from .weather_fleet import measure,summary


def captured(folder,native,report):
    plan = bind(native)
    token = identifier(plan)
    if (report['source_plan']!=token or report['providers']!=['OpenCV'] or
            report['backend']!='opencv' or set(report['results'])!=set(CLIPS)):
        raise ValueError('expected OpenCV results for the same development replay')
    net = Network(ROOT/NETWORKS[0],backend='opencv')
    cv2.setNumThreads(plan['runtime']['opencv_threads'])
    cv2.ocl.setUseOpenCL(False)
    checks = {}
    for key,case in zip(CLIPS,CASES,strict=True):
        width = int(case.rsplit('_',1)[1])
        options = dict(plan,camera=dict(plan['camera'],width=width,height=width*9//16))
        source = STORE/plan['sources'][case]['path']
        path = folder/(key+'.json')
        identity = dict(clip=case,backend='opencv',plan=token)
        if not path.exists():
            rows = execute(options,source,net,'analyzer')
            commit(path,dict(identity=identity,frames=rows))
        frames,checksum = verified(path,identity)
        if len(frames)!=N:
            raise ValueError('incomplete replay')
        checks[key] = checksum
        print(key,checksum,flush=True)
    bind(native)
    return plan,checks


def compare(control,trial,expected):
    outputs = []
    for frames in (control,trial):
        if any(o['model']!=o['visual_model'] for f in frames for o in f['observations']):
            raise ValueError('nonvisual prediction')
        outputs.append([snapshot(f['observations']) for f in frames])
    delta = differences(*outputs)
    if not expected['same_decoded_pixels'] or any(expected[k]!=v for k,v in delta.items()):
        raise ValueError('different backend behavior from the portable replay')
    return delta


def effects(actor,a,b):
    if not a or a.keys()!=b.keys():
        raise ValueError('inconsistent reference opportunities')
    changes = []
    groups = {}
    for role in ('target','secondary'):
        ids = sorted(k for k in a if (k[1]==actor)==(role=='target'))
        if not ids:
            continue
        cpu,opencv = summary([[r[k] for k in ids] for r in (a,b)])
        groups[role] = dict(cpu=cpu,opencv=opencv)
        for k in ids:
            before,after = a[k][0],b[k][0]
            if before!=after:
                changes.append(dict(frame=k[0],reference=k[1],role=role,cpu=before,opencv=after))
    return dict(groups=groups,changes=changes)


def score(folder,native,report,plan,checks):
    token = identifier(plan)
    receipt = read(native/'complete.json')
    data = receipt['data']
    if data['plan']!=token or identifier(data)!=receipt['sha256']:
        raise ValueError('reference receipt mismatch')
    results = {}
    for key,case in zip(CLIPS,CASES,strict=True):
        file = case+'_guarded.json'
        control,c = verified(native/file,dict(clip=case,plan=token,method='guarded'))
        trial,t = verified(folder/(key+'.json'),dict(clip=case,plan=token,backend='opencv'))
        if c!=data['records'][file] or t!=checks[key]:
            raise ValueError('changed observations')
        delta = compare(control,trial,report['results'][key])
        scene = reference_scene(STORE/plan['sources'][case]['path'])
        audits,samples = zip(*(measure(scene,frames) for frames in (control,trial)))
        extras = [{k:r[k] for k in ('edge_calls','duplicate_calls','unexplained_calls')} for r in audits]
        results[key] = dict(case=case,delta=delta,other_calls=dict(cpu=extras[0],opencv=extras[1]),
                            **effects(scene[1],*samples))
    write_once(folder/'effects.json',dict(plan=token,portable=identifier(report),records=checks,
                                         code=digest(Path(__file__)),results=results))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('native',type=Path)
    parser.add_argument('report',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    with lock('portable_effects.lock'):
        args.out.mkdir(exist_ok=True)
        if (args.out/'effects.json').exists():
            parser.error('already analyzed')
        report = read(args.report)
        plan,checks = captured(args.out,args.native,report)
        score(args.out,args.native,report,plan,checks)
