"""Simulated sample clocks attached to the same frozen, untimed optical associations."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from . import age_cancel_trials as held
from . import cancel_fit_trials as fit
from . import small_hidden_trials as small
from . import untimed_change_trials as change
from . import untimed_range_trials as broad
from . import untimed_trials as parent
from .anchor_trials import META,unpack
from .freshness_trials import draw,signature
from .latency_run import exclusive
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

PANELS = dict(cancel=('CancelFit','AgeCancel'),small=('SmallHidden',)*2,
              transfer=('UntimedRange',)*2,dynamic=('UntimedChange',)*2)
CLOCKS = ('fine','standard','coarse','loss','skew','jump','slip','aligned','pulse')
DIRECTORY = 'RelativeClock'


def study(panel,split):
    if split not in ('dev','test'):
        raise ValueError('invalid split')
    module = dict(cancel=fit if split=='dev' else held,small=small,transfer=broad,
                  dynamic=change)[panel]
    return module,PANELS[panel][int(split=='test')]


def extra(panel,switch,pulse,normal,late):
    shapes = parent.profiles(pulse-switch)
    if panel=='cancel':
        return [d*shapes['late'] for d,_ in held.CASES]
    if panel=='small':
        age = small.extra_age(normal,late)
        return [age*shapes.get(k,shapes['late']) if k!='stable' else 0.*pulse
                for k in small.CASES]
    ages = broad.extra_age(normal,late)
    if panel=='dynamic':
        return [ages['nominal']*shapes[k] for _,k in change.CASES]
    if panel=='transfer':
        return [ages[d]*shapes[k] for d,k in broad.CASES]
    raise ValueError('unknown panel')


def simulate(pulse,actual,switch,zero,name,seed):
    """One timestamp draw per payload, shared by all matched arms."""
    rng = np.random.default_rng(int(signature(['relative-clock',name,seed])[:16],16))
    z = np.clip(rng.normal(size=len(pulse)),-3.,3.)
    bias = rng.uniform(-2.,2.)
    random_step = rng.choice((-1.,1.))*(pulse>=zero+rng.uniform(4.,11.))
    missing = rng.random(len(pulse))<.30
    def tag(t,sd=.05,tick=.1):
        return np.rint((t-zero+bias+sd*z)/tick)*tick
    common = tag(actual)
    return np.column_stack((tag(actual,.02,.01),common,tag(actual,.15,.25),
                            np.where(missing,np.nan,common),
                            tag(actual+.02*(pulse-zero)),
                            tag(actual+.45*random_step),tag(actual+.90*random_step),
                            tag(actual-.90*(pulse>=switch)),tag(pulse)))


def attach(scene,name,seed,panel,ns,raw):
    bank = {c:(s,d,k,l,a) for c,s,d,k,l,a in conditions(scene,name,seed)}
    switch,base,_,lookup,args = bank['baseline']
    pulse,normal = args[:2]
    zero = scene[2][0]['t']
    dts = extra(panel,switch,pulse,normal,bank['onset'][4][1])
    epochs = {t-zero:lookup[i] for i,(t,_) in bank['outage'][2].items()}
    rows = raw[:,len(META):len(META)+len(FIELDS)]
    owner = np.repeat(np.arange(9),ns.reshape(9,3).sum(1).astype(int))
    selected = np.flatnonzero(rows[:,0])
    j = np.array([epochs[t] for t in rows[selected,2]],int)
    output = np.full((len(rows),len(CLOCKS)),np.nan)
    tags = [simulate(pulse,normal-dt,switch,zero,name,seed) for dt in dts]
    case = owner[selected]
    output[selected] = np.asarray(tags)[case,j]
    # Independent alignment audit only. Never pass displacement or axes to the clock.
    pos = scene[0]
    actual = normal[j]-np.asarray(dts)[case,j]
    v = pos(actual+.05)-pos(actual-.05)
    axis = v/np.linalg.norm(v,axis=1)[:,None]
    delta = raw[selected,META.index('current')]
    p = base['point'][j]+(pos(actual)-pos(normal[j]))+delta[:,None]*axis
    if not np.allclose(p-scene[1],rows[selected,3:6],rtol=0.,atol=1.e-6):
        raise ValueError('timestamp does not reproduce linked position')
    return output


def fingerprint(study_module,split):
    return signature([study_module.plan(),study_module.SETS[split],
                      sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()])


def path(root,panel,split):
    return root/DIRECTORY/f'{panel}_{split}.npz'


def read(root,panel,split):
    m,folder = study(panel,split)
    meta,rows,_,ns = m.data(root/folder,split)
    with np.load(path(root,panel,split),allow_pickle=False) as a:
        if a['design'].item()!=fingerprint(m,split) or not np.array_equal(a['ns'],ns):
            raise ValueError('different trial design')
        tags = a['tags']
    if tags.shape!=(len(rows),len(CLOCKS)) or np.isinf(tags).any():
        raise ValueError('bad relative timing data')
    return meta,rows,ns,tags


def run(cache,root,deadline):
    folder = root/DIRECTORY
    folder.mkdir(parents=True,exist_ok=True)
    def stop():
        return (time.time()>=deadline or (folder/'STOP').exists() or (root/'STOP').exists()
                or shutil.disk_usage(folder).free<12*1024**3)
    with exclusive(folder):
        fleet = Fleet()
        for split in ('dev','test'):
            for panel in PANELS:
                if stop():
                    return
                dest = path(root,panel,split)
                if dest.exists():
                    read(root,panel,split)
                    continue
                m,name = study(panel,split)
                src = root/name
                if json.loads((src/'design.json').read_text())!=m.plan():
                    raise ValueError('incompatible replay')
                role,start,n = m.SETS[split]
                lengths,batch = [],[]
                for seed in range(start,start+n):
                    if stop():
                        return
                    ns,raw = unpack(src/f'{seed}.gz',seed,role)
                    lengths.append(ns)
                    offset = 0
                    for clip,lens in zip(clips(role),ns.reshape(-1,27),strict=True):
                        scene = draw(clip,seed,cache,fleet)
                        finish = offset+int(lens.sum())
                        batch.append(attach(scene,clip,seed,panel,lens,raw[offset:finish]))
                        offset = finish
                    if offset!=len(raw):
                        raise ValueError('incomplete alignment')
                if stop():
                    return
                tmp = dest.with_suffix('.part')
                with tmp.open('wb') as f:
                    np.savez_compressed(f,tags=np.concatenate(batch),ns=np.concatenate(lengths),
                                        design=fingerprint(m,split))
                tmp.replace(dest)
                print(panel,split,dest.stat().st_size,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('root',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.root,a.until.timestamp())
