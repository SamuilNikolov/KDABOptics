"""Sensitivity of 07R-constrained positions and rates to mount and line alignment."""
import argparse
from collections import defaultdict,deque
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from sitegeo import runways
from . import native_pair_audit as native
from . import optical_velocity as velocity
from . import velocity_audit
from .geometry import intersections
from .recordings import STORE
from .reserve_protocol import digest,identifier,write_once
from .reserve_run import verified
from .score import table
from .track_audit import reference_scene

CASES = [('nominal',0.)]+[(kind,sign*size) for kind,sizes in (
    ('line_m',(2.,5.,10.)),('yaw_deg',(.02,.05,.1)),('pitch_deg',(.02,.05,.1)))
    for size in sizes for sign in (-1,1)]
WINDOW = 1.5


def calibration(right,kind,value):
    """Positive line offset is left of the 07R axis. Heading increases clockwise."""
    if not np.isfinite(value) or (kind=='nominal' and value!=0):
        raise ValueError('invalid perturbation')
    rotation,offset = np.eye(3),np.zeros(3)
    if kind=='line_m':
        axis = runways['07R'][1]
        offset = value*np.array([-axis[1],axis[0],0.])
    elif kind in ('yaw_deg','pitch_deg'):
        direction = np.array([0.,0.,-1.]) if kind=='yaw_deg' else np.asarray(right,float)
        if direction.shape!=(3,) or not np.isclose(np.linalg.norm(direction),1.):
            raise ValueError('expected a unit axis')
        x,y,z = direction/np.linalg.norm(direction)
        cross = np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
        angle = np.radians(value)
        rotation += np.sin(angle)*cross+(1.-np.cos(angle))*(cross@cross)
    elif kind!='nominal':
        raise ValueError('unknown perturbation')
    return rotation,offset


def geometry(eye,rays,right):
    """Reuse the exact station bounds, range limits and parallel-ray rejection."""
    result = []
    for kind,value in CASES:
        rotation,offset = calibration(right,kind,value)
        perturbed = rays@rotation.T
        d = intersections(eye-offset,perturbed,'07R')
        result.append((eye+perturbed*d[:,None],d))
    return result


def infer(lens,frames):
    # Projecting the rays in one batch is a pointwise operation. Only the
    # motion fit combines exposures, using current and past samples per track.
    events,rays = [],[]
    previous = None
    for frame in frames:
        t = frame['t']
        if not np.isfinite(t) or (previous is not None and t<=previous):
            raise ValueError('expected increasing exposure times')
        previous = t
        seen = set()
        for o in frame['observations']:
            track = o['track']
            if track in seen:
                raise ValueError('duplicate track')
            seen.add(track)
            index = None
            if velocity.optical_position(o,'span') is not None:
                if not np.allclose(lens.eye,o['eye_enu'],rtol=0,atol=1.e-6):
                    raise ValueError('changed camera origin')
                index = len(rays)
                rays.append(o['ray_enu'])
            events.append((frame['frame'],t,track,o['visual_model'],index))
    for case,(positions,ranges) in zip(CASES,geometry(lens.eye,np.asarray(rays).reshape(-1,3),lens.R[1]),strict=True):
        histories = {}
        estimates = {}
        for i,t,track,label,j in events:
            q = histories.get(track)
            if q and (t-q[-1][0]>velocity.MAX_GAP+1.e-8 or (label and label!=q[-1][3])):
                del histories[track]
            if j is None or not np.isfinite(ranges[j]):
                continue
            q = histories.setdefault(track,deque())
            while q and t-q[0][0]>WINDOW+1.e-8:
                q.popleft()
            q.append((t,positions[j],ranges[j],label))
            estimates[i,track] = positions[j],velocity.estimate(q,t,WINDOW)
        yield case,estimates


def score(scene,frames):
    rec,actor,gt = scene
    predictions = dict(infer(rec.lenses[0],frames))
    rates,tracks = velocity_audit.reference(scene,frames)
    reference = gt[actor]['state']
    result = {}
    for case,estimates in predictions.items():
        position,speed = {},{}
        for i,track in tracks.items():
            if (i,track) not in estimates:
                continue
            point,fit = estimates[i,track]
            delta = point-reference[i,:3]
            position[i] = np.array([np.hypot(*delta[:2]),delta[2]])
            if i and fit['status']=='accepted':
                speed[i] = np.array([fit['speed_mps'],fit['climb_mps']])-rates[i-1]
        result[case] = position,speed
    return result


def stats(data,fields):
    values = np.asarray(data)
    if not np.isfinite(values).all():
        raise ValueError('invalid spatial error')
    result = dict(n=len(data))
    for j,field in enumerate(fields):
        for q in (50,95):
            result[field+'_abs'+str(q)] = round(float(np.percentile(abs(values[:,j]),q)),5) if len(data) else None
        if field!='horizontal_m':
            result[field+'_bias'] = round(float(np.median(values[:,j])),5) if len(data) else None
    return result


def compare(clips):
    samples,totals,seen = defaultdict(list),defaultdict(int),set()
    for key,scene,frames in clips:
        if key in seen or key[0]!=scene[1]:
            raise ValueError('duplicate or mismatched clip')
        seen.add(key)
        result = score(scene,frames)
        for j in (0,1):
            common = sorted(set.intersection(*(set(v[j]) for v in result.values())))
            for scope in (key[:2],('all','all')):
                totals[scope,j] += len(frames)-j
                for case,values in result.items():
                    samples[scope,j,case,'available'].extend(values[j].values())
                    samples[scope,j,case,'paired'].extend(values[j][i] for i in common)
    if not seen:
        raise ValueError('empty comparison')
    output = defaultdict(list)
    for ((actor,phase),j,(kind,value),cohort),data in sorted(samples.items()):
        fields = ('speed_mps','climb_mps') if j else ('horizontal_m','vertical_m')
        row = dict(actor=actor,phase=phase,variable=kind,offset=value,cohort=cohort,
                   exposures=totals[(actor,phase),j],**stats(data,fields))
        output['velocity' if j else 'position'].append(row)
    return output


def recordings(folder,plan):
    files = native.checked(folder,plan)
    for clip,source in sorted(plan['sources'].items()):
        if not clip.endswith('_1920'):
            continue
        path,key,expected = files[clip,'guarded']
        frames,actual = verified(path,key)
        if expected!=actual:
            raise ValueError('changed observations')
        yield tuple(clip.split('_')[:3]),reference_scene(STORE/source['path']),frames


def run(folder,dest):
    if dest.exists() or not (folder/'complete.json').is_file():
        raise ValueError('use a completed replay and fresh result name')
    plan = native.bind(folder)
    output = compare(recordings(folder,plan))
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/'report'
        stage.mkdir()
        for key,rows in output.items():
            table(stage/(key+'.csv'),rows)
        code = (Path(__file__),Path(native.__file__),Path(velocity.__file__),Path(velocity_audit.__file__))
        write_once(stage/'receipt.json',dict(plan=identifier(plan),source=digest(folder/'complete.json'),
                   code={p.name:digest(p) for p in code},tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return output


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.name.isidentifier() or not args.source.isidentifier():
        parser.error('choose local experiment names')
    output = run(native.ROOT/args.source,native.ROOT/args.name)
    for section in output.values():
        for row in section:
            if row['actor']=='all' and row['variable']=='nominal':
                print(row)
