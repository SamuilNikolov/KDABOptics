"""Stage an offline single-eye UHD capture matched to a 1120-cube control take."""
import argparse
from shutil import disk_usage

import numpy as np

from .capture_control import CASES,check,schedule,score
from .recordings import STORE
from .sensor_delta import camera
from .weather_data import ROOT


def plan(first,cap,repeat=False):
    if cap not in (10,15,30):
        raise ValueError('expected UHD wall cap of 10, 15 or 30')
    for actor,phase,take,edge,control in schedule(first,1120):
        if edge!=1920 or (not repeat and take!=first):
            continue
        args = control.copy()
        args[0] = args[0].replace('E1920_', 'E3840_')+f'_Cap{cap}'
        args[args.index('--edge')+1] = '3840'
        args[args.index('--cap')+1] = str(cap)
        yield actor,phase,take,control,args


def matched(control,args):
    base,settings,_ = check(control,1920)
    rec,meta,stats = check(args,3840)
    if (meta!=settings or not np.array_equal(rec.scene,base.scene)
            or not np.allclose(camera(rec),camera(base),atol=1e-6,rtol=0)):
        raise ValueError('UHD scene and Full HD control disagree')
    return rec,stats


def main():
    from overnight import parse_trial,run_trial
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--first',type=int,default=2)
    p.add_argument('--cap',choices=(10,15,30),type=int,default=30)
    p.add_argument('--repeat',action='store_true',help='include the second matched take')
    p.add_argument('--actor',choices=[actor for actor,_ in CASES])
    p.add_argument('--capture',action='store_true')
    p.add_argument('--score',help='replay all three matched sizes into a new local folder')
    a = p.parse_args()
    if a.score and (not a.score.isidentifier() or (ROOT/a.score).exists()):
        p.error('use a new local results folder')
    trials = [row for row in plan(a.first,a.cap,a.repeat) if not a.actor or row[0]==a.actor]
    for actor,phase,take,control,args in trials:
        parse_trial(args)
        print(control[0],'->',args[0],flush=True)
        if a.capture:
            check(control,1920)
            if not (STORE/args[0]).exists():
                if disk_usage(STORE).free<12*1024**3:
                    raise RuntimeError('less than 12 GiB free')
                run_trial(args,scheduled=False)
        if a.capture or a.score:
            _,stats = matched(control,args)
            print(actor,phase,take,'wall cap',a.cap,'delivery',stats['delivery_fps'],
                  'wall speed',stats['wall_speed'],'p95 age',stats['age_ms95'],flush=True)
    if a.score:
        score(a.score,a.first,1120,uhd_trials=trials)


if __name__=='__main__':
    main()
