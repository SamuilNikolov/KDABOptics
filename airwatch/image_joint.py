"""One control-history budget across both stages of an optical discrepancy check."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import image_confirm as model

MODEL = model.MODEL.with_name('image_joint.json')
BUDGETS = model.timing.defense.BUDGETS
SUITES = dict(original=model.timing.TRAIN,expanded=(*model.timing.TRAIN,'age30','extreme'))
METHODS = ('immediate','joint','negative','penalty','separate')
SALT = 895000


def networks():
    return (model.timing.validate(json.loads(model.timing.MODEL.read_text())),
            model.validate(json.loads(model.MODEL.read_text())))


def signatures():
    return [sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
            for p in (model.timing.MODEL,model.MODEL)]


def scores(a,early,late):
    first = model.immediate(a['x'],early)
    second = model.scores(model.joint(a),late['weights'])['network']
    negative = a['x'][:,model.timing.FEATURES.index('sign')]<0.
    return (np.where(a['issued'],first,-np.inf),
            np.where(a['available']&a['issued'],second,-np.inf),negative)


def margins(logits,early,late,budget,method):
    x,y,negative = logits
    a = x-early['cuts']['network'][budget]
    b = y-late['cuts']['network'][budget]
    if method=='immediate':
        b = np.full_like(a,-np.inf)
    elif method=='negative':
        b = np.where(negative,b,-np.inf)
    elif method=='penalty':
        b = b-2.
    elif method not in ('joint','separate'):
        raise ValueError('unknown joint rule')
    return a,b


def select(pair,cut):
    first = pair[0]>cut
    return first,~first&(pair[1]>cut)


def calibrate(logits,early,late):
    cuts = {}
    for group,channels in SUITES.items():
        cuts[group] = {}
        for budget,p in BUDGETS.items():
            cuts[group][budget] = row = {}
            for method in METHODS:
                peak = np.maximum.reduce([np.maximum(*margins(logits[c],early,late,budget,method))
                                          for c in channels])
                if not len(peak) or np.isnan(peak).any() or np.isposinf(peak).any():
                    raise ValueError('bad calibration scores')
                limit = int(p*len(peak))
                cut = 0. if method=='separate' else float(np.sort(peak)[::-1][limit])
                if not np.isfinite(cut):
                    raise ValueError('insufficient control candidates')
                row[method] = dict(cut=cut,count=int((peak>cut).sum()))
    return cuts


def train(root):
    ds = model.band.sparse.epoch.study.data(root,'cal')
    models = model.band.load_models()
    early,late = networks()
    logits = {}
    for c in SUITES['expanded']:
        tags = model.timing.sample(ds,c,881000)
        a = model.collect(ds,tags,models)[0]
        logits[c] = scores(a,early,late)
    return validate(dict(version=1,models=signatures(),conditions=SUITES,n=len(ds[1]),
                         cuts=calibrate(logits,early,late)))


def validate(spec):
    if (spec['version']!=1 or spec['models']!=signatures() or spec['n']!=8064 or
            {k:tuple(v) for k,v in spec['conditions'].items()}!=SUITES):
        raise ValueError('incompatible calibration')
    for group in SUITES:
        for budget,p in BUDGETS.items():
            for key in METHODS:
                v = spec['cuts'][group][budget][key]
                limit = spec['n'] if key=='separate' else int(p*spec['n'])
                if (not np.isfinite(v['cut']) or (key=='separate' and v['cut']!=0.) or
                        type(v['count']) is not int or not 0<=v['count']<=limit):
                    raise ValueError('invalid cutoff or calibration count')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose a fresh path')
    spec = train(a.root)
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
    print(spec['cuts'])
