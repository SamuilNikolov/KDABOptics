"""Queue integrated velocity and depth studies in one lane after the frozen experiments."""
import argparse
from datetime import datetime
from pathlib import Path

from . import chord_campaign,parallax_campaign
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until,after_chord=False):
    if until.tzinfo is None or until<=now():
        raise ValueError('provide a future deadline with timezone')
    with lock('velocity-and-parallax-batch.lock'):
        jobs = [(name,n,parallax_campaign.run,(mode,root/'Cadence836'))
                for name,n,mode in [('Parallax881',320,'analytical'),('Parallax882',864,'mixed')]]
        for name,*_ in jobs:
            for suffix in ('','.out','.err'):
                if (root/(name+suffix)).exists():
                    raise FileExistsError(name)
        if not after_chord and not chord_campaign.queue(root,until):
            return False
        if not ready(root,'chord880') or {p.name for p in (root/'Chord880'/'jobs').glob('*.json')}!={
                f'{i:05d}.json' for i in range(288)}:
            raise ValueError('incomplete velocity receipts')
        return sequential(root,until,jobs)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--after-chord',action='store_true')
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    print('Complete' if batch(args.root,args.until,args.after_chord) else 'Checkpoint',
          now().isoformat(),flush=True)
