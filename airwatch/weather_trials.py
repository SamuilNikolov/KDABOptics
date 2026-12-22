"""Repeatable local matched precipitation experiments, with reserved test conditions."""
import argparse
import json
from datetime import datetime, timezone
from shutil import disk_usage

from .recordings import WORK, STORE, read

# All levels use the same storm lighting and fixed pavement wetness.
# Keep the final two conditions separate from training and tuning.
CONDITIONS = {
    'Dry': (0.,.009,18,4,-4),
    'Rain': (.65,.009,18,4,-4),
    'Showers': (.35,.005,15,-2,3),
    'Heavy': (.95,.013,20,1,6),
    'ReserveLight': (.22,.007,17,-5,-2),
    'ReserveSquall': (.83,.012,16,3,1),
}


def arguments(name, maneuver, tag):
    rain,fog,hour,east,north = CONDITIONS[name]
    flags = ('--offline --seconds 700 --preset rain --fill 2.3 --compensation 0 --wet .65 '
             '--active 1 --film-eye 0 --ordered --prime --parallel-film --duration 18 --detail '
             '--edge 1280 --cube 1024 --grid 2 --cap 60 --hz 40 --low-lag --dense --fleet-aa '
             '--compact --fan-finish --contact --solar --integrated-sun --finish '
             '--electrons 27000 --psf .4 --falloff .38 --fringe .2').split()
    return [tag,'--program',maneuver,'--hour',str(hour),'--rain',str(rain),'--fog',str(fog),
            '--east-mps',str(east),'--north-mps',str(north),*flags]


def plan():
    for mode in ('departure','landing'):
        for key in ('Dry','Rain'):
            yield key,mode
    for key in list(CONDITIONS)[2:]:
        for mode in ('departure','landing'):
            yield key,mode


def run(capture=False):
    from overnight import parse_trial,run_trial
    WORK.mkdir(exist_ok=True,parents=True)
    for name,mode in plan():
        tag = 'WX_'+name+'_'+mode
        args = arguments(name,mode,tag)
        parse_trial(args)
        if not capture:
            print(tag)
            continue
        path = STORE/tag
        if path.exists():
            if (path/'state.json').exists() and read(path/'state.json')['stage']=='complete':
                if read(path/'request.json')['arguments']!=args:
                    raise ValueError('mismatched configuration '+tag)
                continue
            raise RuntimeError('inspect incomplete capture before restarting '+tag)
        if disk_usage(WORK).free<12*1024**3:
            raise RuntimeError('low disk space')
        run_trial(args,scheduled=False)
        if len(list(path.glob('*/Live.mp4')))!=5:
            raise ValueError(tag)
        with (WORK/'weather_trials.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps(dict(completed=datetime.now(timezone.utc).isoformat(),tag=tag)),file=f)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture',action='store_true')
    run(p.parse_args().capture)
