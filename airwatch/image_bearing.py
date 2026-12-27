"""Synthetic bearing interventions on recorded, already detected aircraft."""
from hashlib import sha256
import json

import numpy as np

from flight import Fleet
from . import freshness_trials
from . import image_epoch_trials as study


# One pixel RMS per axis at the centre of a rectilinear projection.
LENSES = dict(wideHD=(60.,1920),wideUHD=(60.,3840),
              narrowHD=(12.,1920),narrowUHD=(12.,3840))
VARIANTS = ('baseline','recorded','half','centre',*LENSES,'biased')


def pixel(fov,width):
    if not 0.<fov<180. or width<=0:
        raise ValueError('invalid rectilinear lens')
    return 2.*np.tan(np.deg2rad(fov)/2.)/width


def norm(v):
    return np.linalg.norm(v,axis=-1,keepdims=True)


def unit(v):
    length = norm(v)
    if not np.isfinite(length).all() or (length<1.e-8).any():
        raise ValueError('undefined direction')
    return v/length


def jitter(rays,noise,sigma):
    """Use two independent errors in a locally orthogonal image plane."""
    if noise.shape!=rays.shape[:-1]+(2,) or not np.isfinite(sigma) or sigma<0.:
        raise ValueError('invalid angular noise')
    anchor = np.zeros_like(rays)
    vertical = np.abs(rays[...,2])>.99
    anchor[...,2] = ~vertical
    anchor[...,0] = vertical
    east = unit(np.cross(anchor,rays))
    north = np.cross(rays,east)
    return unit(rays+sigma*(noise[...,:1]*east+noise[...,1:]*north))


def rotate(v,angles):
    c,s = np.cos(angles),np.sin(angles)
    x,y,z = v.T
    return np.column_stack((c*x-s*y,s*x+c*y,z))


def reference(cache):
    """Preserve slot/track layout. Simulator associations are used only to build a fixture."""
    fleet = Fleet()
    refs = []
    for name in study.base.clips('test'):
        raw = (cache/(name+'.json')).read_bytes()
        if sha256(raw).hexdigest()!=freshness_trials.clips()[name]:
            raise ValueError('unexpected camera record')
        data = json.loads(raw)
        frames = data['optical']
        times = np.array([f['t'] for f in frames])
        values = fleet.at(times)
        eye = np.array(data['eye'])
        table = study.frames((None,eye,frames,data['targets'],data['actor'],
                              [(f['t'],f) for f in frames]))
        slots = table[:,2:].reshape(len(table),study.SLOTS,5)
        centre = slots[:,:,:3].copy()
        known = np.zeros(centre.shape[:2],bool)
        for i,labels in enumerate(data['targets']):
            for j,key in enumerate(labels):
                if key is not None:
                    centre[i,j] = unit(values[key][i,:3]-eye)
                    known[i,j] = True
        refs.append((name,table,centre,known))
    return refs


def check(ds,refs):
    """Do not apply an ideal bearing to an unrelated track, clip or exposure."""
    lengths,_,camera,_ = ds
    sizes = np.array([len(v[1]) for v in refs])
    if len(lengths)%len(refs) or not np.array_equal(lengths,np.tile(sizes,len(lengths)//len(refs))):
        raise ValueError('clip count or layout mismatch')
    template = np.concatenate([v[1] for v in refs])
    actual = camera.reshape(-1,*template.shape)
    if not np.array_equal(actual[:,:,0],np.broadcast_to(template[:,0],actual[:,:,0].shape)):
        raise ValueError('different exposure epochs')
    slots = actual[:,:,2:].reshape(len(actual),-1,5)
    source = template[:,2:].reshape(-1,5)
    if not (slots[:,:,3:]==source[None,:,3:]).all() or not np.allclose(
            slots[:,:,2],source[None,:,2],atol=1.e-10,rtol=0.):
        raise ValueError('changed track, verification or elevation')
    return len(actual)


def diagnostics(refs):
    rows = []
    for name,table,centre,known in refs:
        slots = table[:,2:].reshape(len(table),study.SLOTS,5)
        target = slots[:,:,4]>0.
        d = norm(slots[:,:,:3][target]-centre[target]).ravel()
        if not len(d):
            raise ValueError('clip has no verified bearings')
        angles = np.rad2deg(2.*np.arcsin(np.clip(d/2.,0.,1.)))
        rows.append(dict(clip=name,frames=len(table),detections=int((slots[:,:,3]>0.).sum()),
                         known=int(known.sum()),target_detections=len(d),
                         target_median_deg=round(float(np.median(angles)),7),
                         target_p95_deg=round(float(np.percentile(angles,95)),7)))
    return rows


def interventions(ds,refs):
    """Paired camera replacements. Never add detections or change delivery time."""
    n = check(ds,refs)
    lengths,ns,c,r = ds
    yield 'baseline',ds
    template = np.concatenate([v[1] for v in refs])
    source = template[:,2:].reshape(-1,study.SLOTS,5)[:,:,:3]
    known = np.concatenate([v[3] for v in refs])
    recorded = source[known]
    centre = np.concatenate([v[2] for v in refs])[known]
    rng = np.random.default_rng(623774)
    noise = rng.standard_normal((n,len(centre),2))
    group = np.repeat(np.arange(len(refs)),[int(v[3].sum()) for v in refs])
    turn = rng.choice([-1.,1.],(n,len(refs)))*np.deg2rad(.05)
    for name in VARIANTS[1:]:
        camera = c.copy()
        slots = camera[:,2:].reshape(n,len(template),study.SLOTS,5)
        # All variants here start with the recorded rays, including unassigned clutter.
        slots[:,:,:,:3] = source[None]
        for i in range(n):
            if name=='recorded':
                continue
            if name=='centre':
                v = centre
            elif name=='half':
                v = unit(centre+recorded)
            elif name=='biased':
                v = rotate(centre,turn[i,group])
            else:
                v = jitter(centre,noise[i],pixel(*LENSES[name]))
            slots[i,:,:,:3][known] = v
        yield name,(lengths,ns,camera,r)
