"""Independent timing seeds for a predeclared repeat on the same camera clips."""
import argparse
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import time

from . import image_epoch_trials as study


# Include the seed range in the archive name and the manifest's image_split.
REPEAT = 'geometry883000x200'
DESIGN = ('test',883000,200)
CACHE = 'cache884000x200'
CONTEXT = 'context885000x120'
LOCAL = 'local886000x160'
SPARSE = 'sparse887000x160'
WEIGHT = 'weight888000x160'
BAND = 'band889000x160'
GUARD = 'guard890000x160'
DEFENSE = 'defense891000x160'
PROXY = 'proxy892000x160'
TIMING = 'timing893000x160'
CONFIRM = 'confirm894000x80'
JOINT = 'joint895000x120'
QUALITY = 'quality896000x120'
JUMP = 'jump897000x120'
BROAD = 'broad898000x120'
SPLITS = {REPEAT:DESIGN,CACHE:('test',884000,200),CONTEXT:('test',885000,120),
          LOCAL:('test',886000,160),SPARSE:('test',887000,160),
          WEIGHT:('test',888000,160),BAND:('test',889000,160),
          GUARD:('test',890000,160),DEFENSE:('test',891000,160),
          PROXY:('test',892000,160),TIMING:('test',893000,160),
          CONFIRM:('test',894000,80),JOINT:('test',895000,120),
          QUALITY:('test',896000,120),JUMP:('test',897000,120),BROAD:('test',898000,120)}


@contextmanager
def registered(name=REPEAT):
    """Expose the extra split only for the duration of a single CLI operation."""
    if name not in SPLITS:
        raise ValueError('unknown replication')
    if name in study.SETS:
        raise RuntimeError('repeat already registered')
    study.SETS[name] = SPLITS[name]
    try:
        yield name
    finally:
        del study.SETS[name]


def data(root,count=None,*,name=REPEAT):
    with registered(name) as split:
        return study.data(root,split,count=count)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('root',type=Path)
    p.add_argument('--panel',choices=SPLITS,default=REPEAT)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    with registered(a.panel) as key:
        study.run(a.root,a.cache,key,a.until.timestamp())
