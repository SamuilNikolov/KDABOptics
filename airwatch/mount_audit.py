"""Match hulls to actual moving crops, preserving nominal bearings for error measurement."""
import argparse
from collections import defaultdict
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import fixed_audit
from .fixed_views import inventory
from .mount_motion import BORDER,WIDTH,HEIGHT,MODES,rotated,virtual
from .mount_replay import ROOT,manifest
from .recordings import MODELS,read,evaluation_labels
from .reserve_protocol import digest,identifier,write_once
from .reserve_run import verified
from .score import table
from .track_audit import hull
from .weather_campaign import lock
from .weather_fleet import verify_clock


class MovingProjection:
    """Evaluation only. Each output pixel samples the moving lens at pixel + shift."""
    def __init__(self,lens,mode,frames):
        if mode not in MODES or not frames:
            raise ValueError('unknown or missing camera sequence')
        self.f,self.eye = lens.f,lens.eye
        self.shift = np.asarray([r['shift'] for r in frames],float)
        if (self.shift.shape!=(len(frames),2) or not np.isfinite(self.shift).all()
                or (abs(self.shift)>BORDER-1).any() or self.shift[0].any()):
            raise ValueError('invalid sensor offset')
        for r,offset in zip(frames,self.shift,strict=True):
            if type(r['accepted'])!=bool or (not r['accepted'] and offset.any()):
                raise ValueError('invalid fallback')
            if mode in ('steady','moving') and (offset.any() or not r['accepted'] or r['confidence'] is not None):
                raise ValueError('unexpected correction in control')
            if mode in ('phase','flow') and not np.isfinite(r['confidence']):
                raise ValueError('invalid support')
        self.center = lens.center-self.shift
        self.lens = lens
        self.rotation = np.stack([rotated(lens,0. if mode=='steady' else r['t']-frames[0]['t']).R
                                  for r in frames])

    def project(self,xyz):
        xyz = np.asarray(xyz,float)
        if xyz.ndim not in (2,3) or len(xyz)!=len(self.shift) or xyz.shape[-1]!=3 or not np.isfinite(xyz).all():
            raise ValueError('expected points aligned with the camera timeline')
        local = np.einsum('nij,n...j->n...i',self.rotation,xyz-self.eye)
        front = local[...,0]>0
        center = self.center if xyz.ndim==2 else self.center[:,None,:]
        pixels = center + self.f*local[...,1:]*[1,-1]/np.maximum(local[...,0:1],1.e-12)
        good = front & np.all((pixels>=-.5)&(pixels<[WIDTH-.5,HEIGHT-.5]),axis=-1)
        return pixels,good

    def residuals(self):
        """Express deviations of the center and corners in nominal image pixels."""
        points = np.array([[0,0],[WIDTH-1,0],[0,HEIGHT-1],[WIDTH-1,HEIGHT-1],self.lens.center])
        uv = (points[None,:,:]-self.center[:,None,:])/[self.f,-self.f]
        local = np.concatenate([np.ones((*uv.shape[:2],1)),uv],axis=-1)
        world = local@np.linalg.inv(self.rotation).transpose(0,2,1)
        nominal = world@self.lens.R.T
        pixel = self.lens.center+self.f*nominal[...,1:]*[1,-1]/nominal[...,0:1]
        error = np.linalg.norm(pixel-points,axis=-1)
        return np.column_stack([error[:,-1],error.max(axis=1)])


def verify_inputs(folder):
    receipt = read(folder/'complete.json')
    data = receipt['data']
    plan = manifest()
    token = identifier(plan)
    if (plan!=read(folder/'plan.json') or receipt['sha256']!=identifier(data)
            or data['plan']!=token or len(data['records'])!=80):
        raise ValueError('changed inputs or incomplete mount replay')
    files = {}
    for clip,mode in plan['design']['order']:
        path = folder/f'{clip}_{mode}.json'
        key = dict(plan=token,clip=clip,mode=mode)
        frames,checksum = verified(path,key)
        if data['records'].get(path.name)!=checksum or len(frames)!=540:
            raise ValueError('unexpected observation record')
        files[clip,mode] = path,key,checksum
    if len(files)!=len(data['records']):
        raise ValueError('unexpected replay order')
    return files


def diagnostics(camera,frames):
    times = np.asarray([[r['filter_ms'],r['compute_ms'],r['synth_ms']] for r in frames],float)
    if not np.isfinite(times).all() or (times<0).any():
        raise ValueError('invalid processing times')
    return np.column_stack([camera.residuals(),[not r['accepted'] for r in frames],
                            times,times[:,:2].sum(axis=1)])


def statistics(values):
    if not len(values) or not np.isfinite(values).all():
        raise ValueError('invalid diagnostics')
    result = dict(frames=len(values),rejected=int(values[:,2].sum()),
                  over_budget=int((values[:,6]>1000/30).sum()))
    for i,label in enumerate(('center_px','worst_px',None,'filter_ms','compute_ms','synth_ms','total_ms')):
        if label:
            for q in (50,95):
                result[label+str(q)] = round(float(np.percentile(values[:,i],q)),5)
    return result


def recordings(folder,stats):
    from flight import Fleet
    files = verify_inputs(folder)
    for actor,phase,coat,rec in inventory():
        fleet = Fleet().at(rec.scene)
        group = {}
        lens = virtual(rec.lenses[0])
        for mode in MODES:
            path,key,checksum = files[f'{actor}_{phase}_{coat}',mode]
            frames,actual = verified(path,key)
            if checksum!=actual:
                raise ValueError('changed camera observations')
            verify_clock(rec.scene,frames)
            camera = MovingProjection(lens,mode,frames)
            view = copy(rec)
            view.lenses = {0:camera}
            gt = {k:evaluation_labels(view,actor=k,fleet=fleet,hull=hull(k)) for k in MODELS}
            group[mode] = ((view,actor,gt),frames)
            measurements = diagnostics(camera,frames)
            for scope in ((actor,phase,coat),(actor,phase,'all'),('all','all',coat),('all','all','all')):
                stats[scope,mode].append(measurements)
        yield (actor,phase,coat),group


def audit(folder):
    target = folder/'audit'
    if not (folder/'complete.json').is_file() or target.exists():
        raise ValueError('expected completed, unaudited camera trials')
    stats = defaultdict(list)
    output = fixed_audit.audit(recordings(folder,stats),modes=MODES)
    output['timing'] = [dict(actor=a,phase=p,coat=c,mode=m,**statistics(np.concatenate(values)))
                        for ((a,p,c),m),values in sorted(stats.items())]
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for key,values in output.items():
            if values:
                table(stage/(key+'.csv'),values)
        write_once(stage/'receipt.json',dict(source=digest(folder/'complete.json'),
                   code={p.name:digest(p) for p in (Path(__file__),Path(fixed_audit.__file__))},
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(target)
    return output


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('use a local development name')
    with lock('mount_replay.lock'):
        report = audit(ROOT/args.name)
        for section in ('paired','timing'):
            for row in report[section]:
                if row['actor']==row['coat']=='all':
                    print(row)
