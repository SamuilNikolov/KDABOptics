"""Calibrate competing distance estimates as one sequential decision."""
from hashlib import sha256
import json

import numpy as np

from . import rebound_model as old
from . import return_model as new
from .rebound_trials import CASES
from .split_scan_model import owners

MODES = ('union','stable','learned')
MODEL = new.MODEL.with_name('return_pair.json')


def previous():
    raw = old.MODEL.read_bytes().replace(b'\r\n',b'\n')
    if sha256(raw).hexdigest()!='a0ec5775d82da378e658301e1e6249413851b96591eec0045669e97893466da8':
        raise ValueError('changed base weights')
    return old.validate(json.loads(raw))


def branches(x,weights,base=None):
    camera = old.scores(x,(previous() if base is None else base)['weights'])['camera']
    d,v = new.scores(x,weights)
    agree = np.max(abs(x[:,:,0]-d[:,None]),axis=1)<=5.
    return dict(camera=camera,union=(v['margin'],d),
                stable=(np.where(agree,v['margin'],-np.inf),d),
                learned=(v['contrast'],d))


def guarded(bank,cuts):
    """The plain path must independently pass its optical gate and
    exceed 750 ms of travel. Both estimates use the same observations.
    """
    camera,mixed = bank['camera']
    margin,plain = bank['union']
    return (camera>cuts['camera']) & (mixed*plain>0.) & np.isfinite(margin) & (margin>0.)


def scale(values,ns):
    peak = np.full(len(ns),-np.inf)
    np.maximum.at(peak,owners(ns),values)
    ctrl = peak[::3].reshape(-1,len(CASES))
    worst = ctrl[:,[CASES.index(case) for case in old.MODES['wide']]].max(axis=1)
    hi,lo = np.quantile(worst,[.98,.90])
    if not np.isfinite([lo,hi]).all() or hi<=lo:
        raise ValueError('insufficient control spread')
    return [float(hi),float(hi-lo)]


def combine(bank,scales):
    def normalized(key):
        center,width = scales[key]
        if not np.isfinite([center,width]).all() or width<=0.:
            raise ValueError('invalid normalization')
        return (bank[key][0]-center)/width
    camera = normalized('camera')
    out = {}
    for k in MODES:
        alternate = normalized(k)
        out[k] = (np.maximum(camera,alternate),
                  np.where(alternate>camera,bank[k][1],bank['camera'][1]))
    return out


def build(folder,weights):
    _,x,ns,_ = old.data(folder,'fit')
    scales = {k:scale(v,ns) for k,(v,d) in branches(x,weights).items()}
    _,x,ns,_ = old.data(folder,'cal')
    cuts = {k:old.thresholds(v,ns)['wide']
            for k,(v,d) in combine(branches(x,weights),scales).items()}
    return dict(scales=scales,cuts=cuts)


def freeze(folder,weights,path):
    pair = build(folder,weights)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(pair,f,indent=2,allow_nan=False)
        f.write('\n')
    return pair
