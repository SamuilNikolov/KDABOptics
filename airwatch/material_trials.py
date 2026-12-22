"""Offline Diamond body material controls for KDAB. Keep this experiment out of training."""
import argparse
from shutil import disk_usage

from .weather_trials import arguments
from .recordings import STORE,read

COATS = ('stock','white','blue','red','repeat')
AIRFRAMES = ('DA62','DA42')
PASSES = ('landing','departure')


def setup(actor,phase,coat,take=1,stepped=False,edge=1280):
    if actor not in AIRFRAMES or phase not in PASSES or coat not in COATS:
        raise ValueError('invalid Diamond trial')
    if type(take)!=int or not 1<=take<=99:
        raise ValueError('invalid recording number')
    prefix = ('CoatStep' if stepped else 'Coat')+('' if take==1 else str(take))
    if edge not in (1280,1536,1920) or (edge!=1280 and not stepped):
        raise ValueError('high resolution requires a supported stepped recording')
    if edge!=1280:
        prefix += f'E{edge}'
    tag = f'{prefix}_{actor}_{phase}_{coat}'
    args = arguments('Heavy',phase,tag)+['--runway-actor',actor]
    args[args.index('--edge')+1] = str(edge)
    if stepped:
        args[args.index('--cap')+1] = '30'
        args.append('--diamond-step')
    if coat not in ('stock','repeat'):
        args += ['--diamond-paint',coat]
    return args


def verify(args):
    folder = STORE/args[0]
    req = read(folder/'request.json')
    if req['offline'] is not True or req['arguments']!=args or read(folder/'state.json')['stage']!='complete':
        raise ValueError('inspect incomplete or mismatched render '+folder.name)
    videos = list(folder.glob('*/Live.mp4'))
    if len(videos)!=1 or not videos[0].stat().st_size:
        raise ValueError('missing video '+folder.name)
    path = videos[0].parent
    info = read(path/'trial.json')
    expected = args[args.index('--diamond-paint')+1] if '--diamond-paint' in args else None
    if (info['edge']!=int(args[args.index('--edge')+1])
            or info['actor']!=args[args.index('--runway-actor')+1] or info['progress'] is not None
            or info.get('step_hz')!=(30 if '--diamond-step' in args else None)
            or info.get('diamond_paint')!=expected):
        raise ValueError('unexpected material, actor or streaming data '+folder.name)
    return path


def main():
    from overnight import parse_trial,run_trial
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--actors',nargs='+',choices=AIRFRAMES,default=AIRFRAMES)
    p.add_argument('--phases',nargs='+',choices=PASSES,default=PASSES)
    p.add_argument('--coats',nargs='+',choices=COATS,default=COATS)
    p.add_argument('--capture',action='store_true')
    p.add_argument('--stepped',action='store_true')
    p.add_argument('--edge',type=int,choices=(1280,1536,1920),default=1280)
    p.add_argument('--take',type=int,default=1,help='independent recording number, starts at one')
    a = p.parse_args()
    for actor in a.actors:
        for phase in a.phases:
            for coat in a.coats:
                args = setup(actor,phase,coat,a.take,a.stepped,a.edge)
                parse_trial(args)
                print(args[0],flush=True)
                if not a.capture:
                    continue
                if not (STORE/args[0]).exists():
                    if disk_usage(STORE).free < 12*1024**3:
                        raise RuntimeError('less than 12 GiB free')
                    run_trial(args,scheduled=False)
                verify(args)


if __name__=='__main__':
    main()
