"""Replay integrated velocity measurements over development tracks on a single local worker."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from flight import Fleet
from . import local_replay,rate_campaign
from .chord_trial import CASES,INDEX,INTERVALS,METHODS,POSITIONS,WINDOW,block,validate
from .elevation_batch import ready,sequential
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip
from .weather_campaign import lock,now


def design(source):
    base = rate_campaign.protocol(source,12)
    files = ('chord_trial','chord_velocity','chord_campaign','joint_motion','scale_velocity')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    plan = dict(experiment='chord880',split='development',source=base['source'],clips=base['clips'],
                baseline=identifier(base),code=code,hz=5,repeats=12,window=WINDOW,index=INDEX,
                cases=list(CASES),positions=list(POSITIONS),intervals=list(INTERVALS),methods=list(METHODS))
    tasks = [dict(seed=i,clip=c) for i in range(12) for c in sorted(plan['clips'])]
    return plan,tasks


def run(source,folder,until):
    if source.resolve()==folder.resolve():
        raise ValueError('expected a fresh output directory')
    plan,tasks = design(source)
    fleet = Fleet()
    def measure(task):
        name = task['clip']
        clip = verified_clip(source,name)
        return list(block(fleet,clip,name,task['seed']))
    return local_replay.run(folder,until,plan,tasks,measure,validate)


def queue(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future deadline with timezone')
    with lock('chord-batch.lock'):
        for suffix in ('','.out','.err'):
            if (root/('Chord880'+suffix)).exists():
                raise FileExistsError('Chord880')
        limit = min(until,now()+timedelta(hours=3))
        print(now().isoformat(),'waiting for batch878',flush=True)
        while not ready(root,'batch878'):
            if now()>=limit:
                return False
            time.sleep(12.)
        for name,count in [('Pass878',680),('Exposure879',1700)]:
            files = {p.name for p in (root/name/'jobs').glob('*.json')}
            if not ready(root,name.lower()) or files!={f'{i:05d}.json' for i in range(count)}:
                raise ValueError('incomplete '+name)
        return sequential(root,until,[('Chord880',288,run,(root/'Cadence836',))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path,nargs='?')
    p.add_argument('--queue',action='store_true')
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.queue:
        if a.folder:
            p.error('queue expects the study root only')
        print('Complete' if queue(a.source,a.until) else 'Checkpoint',now().isoformat(),flush=True)
    elif a.folder:
        run(a.source,a.folder,a.until)
    else:
        p.error('expected destination')
