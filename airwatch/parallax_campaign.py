"""Run a measured layout study with one analytical second optical station."""
import argparse
from datetime import datetime
from itertools import product
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import fingerprint
from .parallax_trial import (BASELINES,EXPOSURES,LAYOUTS,MODES,PROFILES,RULES,SHIFTS,
                             evaluate,inputs,validate)
from .phase_inputs import PHASES
from .rate_campaign import protocol
from .recordings import MODELS
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def design(mode,source):
    if mode not in MODES:
        raise ValueError('unknown camera configuration')
    files = ('paired_bearings','parallax_trial','parallax_campaign','phase_inputs','step_replay',
             'local_replay','reserve_protocol','weather_campaign','recordings','rate_campaign')
    code = fingerprint()
    for k in files:
        path = 'airwatch/'+k+'.py'
        code[path] = digest(PROJECT/path)
    plan = dict(experiment='parallax881' if mode=='analytical' else 'parallax882',mode=mode,
                split='development',layouts=list(LAYOUTS),baselines=list(BASELINES),
                profiles=list(PROFILES),rules=list(RULES),shifts=[list(k) for k in SHIFTS],code=code)
    if mode=='analytical':
        tasks = [dict(actor=a,phase=p,seed=i) for i,a,p in product(range(8),MODELS,PHASES)]
    else:
        base = protocol(source,12)
        plan.update(source=base['source'],clips=base['clips'],frames=list(EXPOSURES))
        tasks = [dict(clip=name,frame=j,seed=i)
                 for i,name,j in product(range(12),sorted(plan['clips']),EXPOSURES)]
    return dict(plan,roster=identifier(tasks)),tasks


def run(mode,source,folder,until):
    if folder.resolve()==source.resolve():
        raise ValueError('expected a fresh study destination')
    plan,tasks = design(mode,source)
    fleet = Fleet()
    def measure(spec):
        clip = verified_clip(source,spec['clip']) if mode=='mixed' else None
        if clip is not None and clip['actor']!=spec['clip'].rsplit('_',1)[1]:
            raise ValueError('unexpected actor')
        return evaluate(inputs(fleet,spec,clip),spec,mode=='analytical')
    return local_replay.run(folder,until,plan,tasks,measure,validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=MODES)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.mode,a.source,a.folder,a.until)
