"""Project evaluation hulls at their actual scanned rows in a completed shake experiment."""
import argparse
from collections import defaultdict
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import fixed_audit,mount_audit
from .mount_motion import WIDTH,HEIGHT,SENSOR,BORDER,virtual
from .recordings import MODELS,Recording,STORE,evaluation_labels,read
from .reserve_protocol import digest,identifier,write_once
from .reserve_run import verified
from .row_readout import orientation,offsets
from .row_replay import DELAYS,ROOT,manifest
from .score import table
from .track_audit import hull
from .weather_campaign import lock
from .weather_fleet import verify_clock


class ScannedProjection(mount_audit.MovingProjection):
    """Solve the row-time fixed point for a frozen world and a moving pinhole."""
    def __init__(self,lens,frames,ms):
        super().__init__(lens,'flow',frames)
        self.elapsed = np.array([r['t']-frames[0]['t'] for r in frames])
        if not np.isfinite(self.elapsed).all() or np.any(np.diff(self.elapsed)<=0):
            raise ValueError('invalid scene clock')
        self.ms = ms
        offsets(0.,ms)

    def poses(self,y):
        # Outside the physical scan, extend the endpoint pose only to decide visibility.
        row = np.clip(y+self.shift[:,None,1]+BORDER,0,SENSOR[1]-1)
        return orientation(self.elapsed[:,None]+offsets(row,self.ms))

    def project(self,xyz):
        xyz = np.asarray(xyz,float)
        if (xyz.ndim not in (2,3) or len(xyz)!=len(self.shift) or xyz.shape[-1]!=3
                or not np.isfinite(xyz).all()):
            raise ValueError('invalid hulls')
        if self.ms==0:
            return super().project(xyz)
        xyz3 = xyz[:,None,:] if xyz.ndim==2 else xyz
        local = (xyz3-self.eye)@self.lens.R.T
        mid = self.center[:,None,:]
        y = np.broadcast_to(mid[:,:,1],local.shape[:2])
        for _ in range(9):
            moving = np.einsum('...ij,...j->...i',self.poses(y),local)
            front = moving[...,0]>0
            pixels = mid+self.f*moving[...,1:]*[1,-1]/np.maximum(moving[...,0:1],1.e-12)
            new = pixels[...,1]
            if np.max(np.abs(y-new))<1.e-5:
                break
            y = new
        else:
            raise ValueError('rolling projection failed to converge')
        valid = front & np.all((pixels>=-.5)&(pixels<[WIDTH-.5,HEIGHT-.5]),axis=-1)
        return (pixels[:,0],valid[:,0]) if xyz.ndim==2 else (pixels,valid)

    def residuals(self):
        points = np.array([[0,0],[WIDTH-1,0],[0,HEIGHT-1],[WIDTH-1,HEIGHT-1],self.lens.center])
        uv = (points[None,:,:]-self.center[:,None,:])/[self.f,-self.f]
        local = np.concatenate([np.ones((*uv.shape[:2],1)),uv],axis=-1)
        nominal = np.einsum('...ji,...j->...i',self.poses(points[None,:,1]),local)
        actual = self.lens.center+self.f*nominal[...,1:]*[1,-1]/nominal[...,0:1]
        error = np.linalg.norm(actual-points,axis=-1)
        return np.column_stack([error[:,-1],error.max(axis=1)])


def checked(folder,spec):
    report = read(folder/'complete.json')
    data = report['data']
    token = identifier(spec)
    if (read(folder/'plan.json')!=spec or identifier(data)!=report['sha256']
            or data['plan']!=token or len(data['records'])!=24):
        raise ValueError('inconsistent readout plan or records')
    refs = {}
    for clip,ms in spec['design']['order']:
        path = folder/f'{clip}_{ms}.json'
        identity = dict(plan=token,clip=clip,delay_ms=ms)
        frames,h = verified(path,identity)
        if len(frames)!=540 or data['records'].get(path.name)!=h:
            raise ValueError('unexpected frame count or changed record')
        refs[clip,ms] = path,identity,h
    if set(refs)!={(k,m) for k in spec['sources'] for m in DELAYS}:
        raise ValueError('incomplete comparison')
    return refs


def scenes(spec,refs,stats):
    from flight import Fleet
    for clip,src in sorted(spec['sources'].items()):
        actor,phase,coat = clip.split('_')
        rec = Recording(STORE/src['path'])
        if read(rec.path/'trial.json')['actor']!=actor:
            raise ValueError('unexpected primary')
        fleet = Fleet().at(rec.scene)
        group = {}
        for ms in DELAYS:
            file,identity,expected = refs[clip,ms]
            frames,h = verified(file,identity)
            if h!=expected:
                raise ValueError('record changed while scoring')
            verify_clock(rec.scene,frames)
            camera = ScannedProjection(virtual(rec.lenses[0]),frames,ms)
            view = copy(rec)
            view.lenses = {0:camera}
            gt = {k:evaluation_labels(view,actor=k,fleet=fleet,hull=hull(k)) for k in MODELS}
            group[ms] = ((view,actor,gt),frames)
            costs = mount_audit.diagnostics(camera,frames)
            for scope in ((actor,phase,coat),(actor,phase,'all'),('all','all',coat),('all','all','all')):
                stats[scope,ms].append(costs)
        print(clip,flush=True)
        yield (actor,phase,coat),group


def audit(folder):
    dest = folder/'audit'
    if dest.exists() or not (folder/'complete.json').exists():
        raise ValueError('expected completed unscored experiment')
    spec = manifest()
    refs = checked(folder,spec)
    stats = defaultdict(list)
    result = fixed_audit.audit(scenes(spec,refs,stats),modes=DELAYS)
    result['timing'] = [dict(actor=a,phase=p,coat=c,mode=m,**mount_audit.statistics(np.concatenate(v)))
                        for ((a,p,c),m),v in sorted(stats.items())]
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for key,rows in result.items():
            if rows:
                table(stage/(key+'.csv'),rows)
        code = [Path(__file__),Path(mount_audit.__file__),Path(fixed_audit.__file__)]
        write_once(stage/'receipt.json',dict(source=digest(folder/'complete.json'),
                   code={p.name:digest(p) for p in code},
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('use a local replay name')
    with lock('row_audit.lock'):
        report = audit(ROOT/args.name)
        for section in ('coverage','timing'):
            for row in report[section]:
                if row['actor']==row['coat']=='all':
                    print(row)
