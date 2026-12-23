"""Bounded paired camera replays, following the clock-window comparison when queued."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from flight import Fleet
from . import local_replay,chord_campaign,closure_trial as experiment
from .elevation_batch import ready,sequential
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,identifier
from .step_replay import verified_clip
from .weather_campaign import lock,now


def design(source):
    prior,specs = chord_campaign.design(source)
    files = ['airwatch/'+k+'.py' for k in ('closure_campaign','closure_trial','kinematic_closure')]
    files.append('docs/MOTION_CLOSURE.md')
    plan = dict(experiment='closure909',split='development',prior=identifier(prior),clips=prior['clips'],
                code={p:fingerprint_file(PROJECT/p) for p in files},tasks=identifier(specs),
                arms=[list(k) for k in experiment.ARMS],index=experiment.INDEX,hz=5,threshold=2.,
                limits={str(k):v for k,v in experiment.closure.LIMITS.items()},
                methods=list(experiment.closure.METHODS),scales=list(experiment.POINTS))
    return plan,specs


def run(source,folder,until):
    plan,jobs = design(source)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,jobs,
        lambda spec:experiment.block(fleet,verified_clip(source,spec['clip']),spec),experiment.validate)


def queue(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cutoff')
    with lock('closure-batch.lock'):
        for name in ('Closure909','closure909.out','closure909.err'):
            if (root/name).exists():
                raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch908',flush=True)
        while not ready(root,'batch908'):
            if now()>=until:
                return False
            time.sleep(5.)
        if not ready(root,'window908') or len(list((root/'Window908'/'jobs').glob('*.json')))!=1728:
            raise ValueError('incomplete clock window panel')
        return sequential(root,until,[('Closure909',288,run,(root/'Cadence836',))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--queue',action='store_true')
    p.add_argument('--out',type=Path)
    a = p.parse_args()
    if a.queue==(a.out is not None):
        p.error('provide either --out or --queue')
    if a.queue:
        print('Complete' if queue(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
    else:
        run(a.root/'Cadence836',a.out,a.until)
