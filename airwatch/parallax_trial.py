"""Survey design for a second camera. Synthetic or analytical primary, analytical secondary."""
from dataclasses import dataclass
from itertools import product

import numpy as np

from flight import sample
from sitegeo import runways
from .geometry import unit
from .paired_bearings import Bearing,locate,compare
from .phase_inputs import EYE,onset,geometry
from .reserve_protocol import identifier

LAYOUTS = ('along','across')
BASELINES = (.5,10,25,50,100,200)
EXPOSURES = (150,300,420)
MODES = ('analytical','mixed')
PROFILES = ('tight','standard','wide','reference2','guard20','ignore20','yaw_shared','yaw_split','pitch_bias')
SHIFTS = (('forward',25),('forward',50),('forward',150),('up',10),('up',25),('north',25),('east',25))
FIELDS = ('east','north','up','forward')
RULES = ('unique','widest')
CAP = 100.


@dataclass(frozen=True)
class Scene:
    actor: str
    point: np.ndarray
    later: np.ndarray
    rays: list
    references: list
    geometry: dict


def inputs(fleet,spec,clip=None):
    if clip is None:
        actor = spec['actor']
        station = onset(fleet,actor,spec['phase'],spec['seed'],'development')
        refs = [actor]
    else:
        actor = clip['actor']
        i = spec['frame']
        frame = clip['optical'][i]
        station = frame['t']+fleet.info[actor]['offset']
        refs = clip['targets'][i]
        if not np.allclose(clip['eye'],EYE,atol=.001,rtol=0.):
            raise ValueError('wrong primary camera')
        rays = []
        for obs in frame['observations']:
            if not np.allclose(obs['eye_enu'],EYE,atol=.001,rtol=0.):
                raise ValueError('changed optical center')
            rays.append((np.array(obs['ray_enu']),obs['width_px']))
        if len(refs)!=len(rays):
            raise ValueError('invalid reference roster')
    track = fleet.tracks[actor]
    point,later = sample(track,station+np.array([0.,.02]))[:,:3]
    if np.linalg.norm(later-point)>.02*CAP+1.e-8:
        raise ValueError('motion outside the declared test limit')
    if clip is None:
        rays = [(unit(point-EYE),1.)]
    return Scene(actor,point,later,rays,refs,geometry(track,station))


def perturb(ray,yaw,pitch):
    right = unit(np.cross(ray,[0.,0.,1.]))
    if np.linalg.norm(right)<.99:
        raise ValueError('undefined camera right')
    x,y = np.radians([yaw,pitch])
    return unit(ray+right*np.tan(x)+np.cross(right,ray)*np.tan(y))


def effects(spec):
    rng = np.random.default_rng(int(identifier(['parallax881',spec])[:14],16))
    # Two independent surveying errors and small bounded pointing errors.
    survey = unit(rng.normal(size=(2,3)))*.1
    angles = unit(rng.normal(size=(2,2)))*.012
    bias = float(rng.choice([-1.,1.]))*.1
    return survey,angles,bias,rng.normal(size=3)*3.


def instruments(scene,layout,baseline,profile,effects,analytic):
    survey,angles,bias,_ = effects
    dx,dy = runways['07L'][1][:2]
    offset = np.array([dx,dy,0.] if layout=='along' else [-dy,dx,0.])*baseline
    eye = EYE+offset
    target = scene.later if profile in ('guard20','ignore20') else scene.point
    bound = dict(tight=.02,wide=.1).get(profile,.05)
    lateral = bias if profile in ('yaw_shared','yaw_split') else 0.
    vertical = bias if profile=='pitch_bias' else 0.
    radius = .1+(2. if profile=='reference2' else 0.)
    first = []
    for ray,width in scene.rays:
        delta = angles[0] if analytic else (0.,0.)
        observed = perturb(ray,lateral+delta[0],vertical+delta[1])
        first.append((Bearing(EYE+survey[0],observed,bound,radius),width))
    yaw = -lateral if profile=='yaw_split' else lateral
    second = perturb(unit(target-eye),angles[1,0]+yaw,angles[1,1]+vertical)
    return first,Bearing(eye+survey[1],second,bound,radius+(.02*CAP if profile=='guard20' else 0.))


def choose(options,second):
    """Optical decisions only. The unique rule rejects ambiguity before any report is seen."""
    if not options:
        return {k:(None,dict(status='absent')) for k in RULES}
    pairs = [(i,locate(camera,second)) for i,(camera,_) in enumerate(options)]
    viable = [v for v in pairs if v[1]['status']!='inconsistent']
    unique = viable[0] if len(viable)==1 else (None,dict(status='ambiguous' if viable else 'inconsistent'))
    widest = pairs[max(range(len(pairs)),key=lambda i:options[i][1])]
    return dict(unique=unique,widest=widest)


def reports(location,position,shifts):
    if location['status'] not in ('bounded','unbounded'):
        return None
    def check(p):
        return compare(location,p,9.)['components']
    base = check(position)
    output = [check(position+shift)[key] for (key,_),shift in zip(SHIFTS,shifts,strict=True)]
    return base,output


def score(scene,index,location,values,shifts):
    status = location['status']
    if values is None:
        return dict(status=status)
    label = scene.references[index]
    link = 'verified' if label==scene.actor else 'wrong' if label else 'unknown'
    base,output = values
    ref = np.array(location['forward_enu'])
    truth = [float(shift@(ref if k=='forward' else np.eye(3)[FIELDS.index(k)]))
             for (k,_),shift in zip(SHIFTS,shifts,strict=True)]
    return dict(status=status,link=link,
                control=[[base[k]['low_m'],base[k]['high_m']] for k in FIELDS],
                signs=[r['sign'] for r in output],truth=truth)


def evaluate(scene,spec,analytic):
    draw = effects(spec)
    sign = (-1)**spec['seed']
    shifts = [sign*m*(unit(scene.point-EYE) if k=='forward' else np.eye(3)[FIELDS.index(k)])
              for k,m in SHIFTS]
    data = []
    for layout,distance,profile in product(LAYOUTS,BASELINES,PROFILES):
        cameras = instruments(scene,layout,distance,profile,draw,analytic)
        observations = choose(*cameras)
        results = {k:reports(loc,scene.point+draw[3],shifts) for k,(_,loc) in observations.items()}
        outcomes = {k:score(scene,i,loc,results[k],shifts) for k,(i,loc) in observations.items()}
        data.append(dict(layout=layout,metres=distance,profile=profile,results=outcomes))
    return dict(rows=data,geometry=scene.geometry,candidates=len(scene.rays),
                report_noise_m=float(np.linalg.norm(draw[3])))


def validate(spec,block):
    rows = block['rows']
    analytic = 'clip' not in spec
    if ([(r['layout'],r['metres'],r['profile']) for r in rows]!=list(product(LAYOUTS,BASELINES,PROFILES))
            or not np.isfinite(list(block['geometry'].values())).all() or not 0.<=block['report_noise_m']<np.inf
            or block['geometry']['range_m']<=0 or block['candidates']<0):
        raise ValueError('incomplete station')
    for row in rows:
        results = row['results']
        if set(results)!=set(RULES) or block['candidates']<=1 and results['widest']!=results['unique']:
            raise ValueError('single candidate decisions changed')
        for rule,r in results.items():
            status = r['status']
            if status in ('absent','inconsistent','ambiguous'):
                if (status=='absent')!=(block['candidates']==0) or status=='ambiguous' and rule!='unique':
                    raise ValueError('invalid withholding reason')
                if analytic and row['profile'] in ('tight','standard','wide','reference2','guard20'):
                    raise ValueError('bounded analytical geometry was rejected')
                continue
            if (status not in ('bounded','unbounded') or r['link'] not in ('verified','wrong','unknown')
                    or len(r['control'])!=4 or (status=='unbounded')!=any(None in v for v in r['control'])
                    or analytic and r['link']!='verified'):
                raise ValueError('invalid station outcome')
            for lo,hi in r['control']:
                if (any(not np.isfinite(x) for x in (lo,hi) if x is not None)
                        or lo is not None and hi is not None and hi-lo<18.-1.e-7):
                    raise ValueError('invalid discrepancy limits')
                if (analytic and row['profile'] in ('tight','standard','wide','reference2','guard20')
                        and block['report_noise_m']<=9. and
                        (lo is not None and lo>0. or hi is not None and hi<0.)):
                    raise ValueError('lost admissible analytical target')
            for (key,m),t,s in zip(SHIFTS,r['truth'],r['signs'],strict=True):
                lo,hi = r['control'][FIELDS.index(key)]
                expected = 1 if lo is not None and lo+t>0. else -1 if hi is not None and hi+t<0. else 0
                if (not abs(t)<=m+1.e-7 or key!='forward' and t!=(-1)**spec['seed']*m or s!=expected):
                    raise ValueError('shift or calculation mismatch')
