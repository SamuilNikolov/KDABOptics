"""Validate and score row-dependent flow correction against the recorded translation control."""
import argparse
from collections import defaultdict
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import fixed_audit,mount_audit,row_audit
from .mount_motion import WIDTH,HEIGHT,virtual
from .recordings import MODELS,Recording,STORE,evaluation_labels,read
from .reserve_protocol import digest,identifier,write_once
from .reserve_run import verified
from .row_flow import MID,SPAN,warp
from .row_flow_replay import ARMS,MS,ROOT,plan
from .score import table
from .track_audit import hull
from .weather_campaign import lock
from .weather_fleet import verify_clock

MODES = ('translation',*ARMS)


class CorrectedProjection(row_audit.ScannedProjection):
    def __init__(self,lens,frames):
        super().__init__(lens,frames,MS)
        self.slope = np.array([f['slope'] for f in frames],float)
        for s,d,r in zip(self.shift,self.slope,frames,strict=True):
            warp(s,d)
            if d.any() and not r['accepted']:
                raise ValueError('invalid rejection')
        if self.slope[0].any():
            raise ValueError('first exposure must be uncorrected')

    def project(self,xyz):
        raw,inside = super().project(xyz)
        shape = raw.shape
        p = raw.reshape(len(raw),-1,2)
        factor = (p[:,:,1]-MID)/(SPAN+self.slope[:,None,1])
        corrected = (p-self.slope[:,None,:]*factor[:,:,None]).reshape(shape)
        # Only points just outside the old crop can become newly visible. Confirm depth.
        valid = np.all((corrected>=-.5)&(corrected<[WIDTH-.5,HEIGHT-.5]),axis=-1)
        recovered = valid & ~inside
        if recovered.any():
            delta = (np.asarray(xyz)[recovered]-self.eye)@self.lens.R.T
            rotations = self.poses(p[:,:,1]).reshape((*shape[:-1],3,3))[recovered]
            valid[recovered] = np.sum(rotations[:,0,:]*delta,axis=1)>0
        return corrected,valid

    def residuals(self):
        points = np.array([[0,0],[WIDTH-1,0],[0,HEIGHT-1],[WIDTH-1,HEIGHT-1],self.lens.center])
        raw = points[None,:,:]+self.slope[:,None,:]*(points[None,:,1:2]-MID)/SPAN
        uv = (raw-self.center[:,None,:])/[self.f,-self.f]
        local = np.concatenate([np.ones((*uv.shape[:2],1)),uv],axis=-1)
        nominal = np.einsum('...ji,...j->...i',self.poses(raw[:,:,1]),local)
        actual = self.lens.center+self.f*nominal[...,1:]*[1,-1]/nominal[...,0:1]
        error = np.linalg.norm(actual-points,axis=-1)
        return np.column_stack([error[:,-1],error.max(axis=1)])


def checked(source,folder,spec):
    item = read(folder/'complete.json')
    token = identifier(spec)
    data = item['data']
    if (identifier(data)!=item['sha256'] or data['plan']!=token or len(data['records'])!=16
            or spec!=read(folder/'plan.json')):
        raise ValueError('changed flow replay')
    control = read(source/'complete.json')['data']
    refs = {}
    for clip in spec['sources']:
        for mode in MODES:
            if mode=='translation':
                file = source/f'{clip}_{MS}.json'
                key = dict(clip=clip,delay_ms=MS,plan=control['plan'])
                expected = control['records'][file.name]
            else:
                file = folder/f'{clip}_{mode}.json'
                key = dict(clip=clip,mode=mode,plan=token)
                expected = data['records'][file.name]
            frames,h = verified(file,key)
            if h!=expected or len(frames)!=540:
                raise ValueError('inconsistent observations')
            refs[clip,mode] = file,key,h
    return refs


def scenes(spec,refs,stats):
    from flight import Fleet
    for clip,src in sorted(spec['sources'].items()):
        actor,phase,coat = clip.split('_')
        rec = Recording(STORE/src['path'])
        if read(rec.path/'trial.json')['actor']!=actor:
            raise ValueError('incorrect actor')
        fleet = Fleet().at(rec.scene)
        group = {}
        for mode in MODES:
            file,key,expected = refs[clip,mode]
            frames,h = verified(file,key)
            if h!=expected:
                raise ValueError('changed observations')
            verify_clock(rec.scene,frames)
            lens = virtual(rec.lenses[0])
            camera = (row_audit.ScannedProjection(lens,frames,MS) if mode=='translation'
                      else CorrectedProjection(lens,frames))
            view = copy(rec)
            view.lenses = {0:camera}
            gt = {k:evaluation_labels(view,actor=k,fleet=fleet,hull=hull(k)) for k in MODELS}
            group[mode] = ((view,actor,gt),frames)
            costs = mount_audit.diagnostics(camera,frames)
            for scope in ((actor,phase,coat),(actor,phase,'all'),('all','all',coat),('all','all','all')):
                stats[scope,mode].append(costs)
        print(clip,flush=True)
        yield (actor,phase,coat),group


def audit(source,folder):
    dest = folder/'audit'
    if dest.exists() or not (folder/'complete.json').exists():
        raise ValueError('expected completed unscored experiment')
    spec = plan(source)
    refs = checked(source,folder,spec)
    stats = defaultdict(list)
    report = fixed_audit.audit(scenes(spec,refs,stats),modes=MODES)
    report['timing'] = [dict(actor=a,phase=p,coat=c,mode=m,**mount_audit.statistics(np.concatenate(v)))
                        for ((a,p,c),m),v in sorted(stats.items())]
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for name,rows in report.items():
            if rows:
                table(stage/(name+'.csv'),rows)
        code = [Path(__file__),Path(row_audit.__file__),Path(fixed_audit.__file__),Path(mount_audit.__file__)]
        write_once(stage/'receipt.json',dict(source=digest(folder/'complete.json'),control=spec['control'],
                   code={p.name:digest(p) for p in code},
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.source.isidentifier() or not args.name.isidentifier():
        parser.error('use local names')
    with lock('row_flow_audit.lock'):
        report = audit(ROOT/args.source,ROOT/args.name)
        for row in report['coverage']:
            if row['actor']==row['coat']=='all':
                print(row)
