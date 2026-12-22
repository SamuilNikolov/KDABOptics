"""Measure camera readback without a video encoder. No recognition or reference poses."""
import argparse
from shutil import disk_usage
from types import SimpleNamespace

import numpy as np

from optics import lens_from_record
from .capture_control import CASES,check,conditions,schedule,timing,verify_source
from .recordings import read,STORE
from .score import table
from .sensor_delta import camera
from .uhd_trial import plan
from .weather_data import ROOT


def runs(first,actor,window=False,single_ray=False):
    if single_ray and not window:
        raise ValueError('single-ray trial needs the compact UHD path')
    full = [r for r in schedule(first,1120) if r[0]==actor and r[2]==first]
    uhd, = [r for r in plan(first,30) if r[0]==actor]
    for a,p,t,e,args in [*full,(*uhd[:3],3840,uhd[-1])]:
        if window:
            if e==3840:
                tag = '_WindowOneRay' if single_ray else '_WindowTransport'
                request = [args[0]+tag,*args[1:],'--transport-only','--window-uhd']
                if single_ray:
                    request[request.index('--grid')+1] = '1'
                yield e,request
        else:
            yield e,[args[0]+'_Transport',*args[1:],'--transport-only']


def summarize(info,ticks,reference):
    """Keep overloads in the timing table. Only complete streams qualify as continuous."""
    stats = info['stats']
    if (ticks.shape!=(stats['n'],6) or len(ticks)<3 or not np.isfinite(ticks).all()
            or not np.all(np.diff(ticks,axis=0)>0) or not stats['first_eye_only']):
        raise ValueError('malformed timing sequence')
    start,pub,read_at,scene,serial,frame = ticks.T
    jumps = (scene-reference[0])*30
    slots = np.rint(jumps).astype(int)
    if (np.any(start>pub) or np.any(pub>read_at) or np.any(ticks[:,4:]%1)
            or not np.allclose(slots,jumps,atol=1e-6,rtol=0)
            or not np.array_equal(slots-slots[0],frame-frame[0])
            or not np.allclose(reference,reference[0]+np.arange(540)/30,atol=1.1e-8,rtol=0)
            or slots[0]<0 or slots[-1]<540 or stats['gpu_skips']<0
            or stats['skipped']!=serial[-1]-serial[0]+1-len(ticks)):
        raise ValueError('inconsistent transport clocks')
    span = start[-1]-start[0]
    fps = (len(ticks)-1)/(read_at[-1]-read_at[0])
    age = np.percentile((read_at-start)*1000,95)
    hz = (frame[-1]-frame[0])/span
    for key,value in [('delivery_fps',fps),('render_ticks_hz',hz),('p95_age_ms',age)]:
        if abs(stats[key]-value)>.001:
            raise ValueError('timing summary mismatch')
    missing = 540-int(sum(slots<540))
    complete = not (missing or stats['gpu_skips'] or stats['skipped'] or slots[-1]!=540)
    if complete:
        timing(info,ticks)
    return dict(continuous=complete,missing=missing,gpu_skips=stats['gpu_skips'],
                skipped=stats['skipped'],render_hz=round(hz,4),delivery_fps=round(fps,4),
                age_ms95=round(age,4),readback_ms95=round(np.percentile((pub-start)*1000,95),4),
                reader_ms95=round(np.percentile((read_at-pub)*1000,95),4))


def measure(args,edge,base,settings):
    path = STORE/args[0]
    if read(path/'request.json')['arguments']!=args or read(path/'state.json')['stage']!='complete':
        raise ValueError('mismatched transport request')
    trial, = path.glob('*/trial.json')
    info = read(trial)
    verify_source(info,1120)
    lens = lens_from_record(dict(edge=edge,cameras=info['lenses']),0,True)
    expected = dict(settings,grid=int(args[args.index('--grid')+1]))
    if (info['edge']!=edge or conditions(info)!=expected or (trial.parent/'Live.mp4').exists()
            or not np.allclose(camera(SimpleNamespace(lenses={0:lens})),camera(base),atol=1e-6,rtol=0)):
        raise ValueError('different camera or encoding enabled')
    ticks = np.loadtxt(trial.parent/'timestamps.csv',delimiter=',',skiprows=1)
    return summarize(info,ticks,base.scene)


def main():
    from overnight import parse_trial,run_trial
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--first',type=int,default=2)
    p.add_argument('--actor',choices=[s[0] for s in CASES],default='DA42')
    p.add_argument('--capture',action='store_true')
    p.add_argument('--edge',type=int,choices=(1280,1920,3840))
    p.add_argument('--window',action='store_true',help='only measure the compact UHD stream')
    p.add_argument('--single-ray',action='store_true',help='experimental one sample per UHD pixel instead of a 2 by 2 grid')
    a = p.parse_args()
    if a.window and a.edge not in (None,3840):
        p.error('window transfer requires UHD')
    if a.single_ray and not a.window:
        p.error('use --window with --single-ray')
    if not a.name.isidentifier() or (ROOT/a.name).exists():
        p.error('choose a new local folder name')
    control, = [r[3] for r in plan(a.first,30) if r[0]==a.actor]
    base,settings,_ = check(control,1920)
    results = []
    for edge,args in runs(a.first,a.actor,a.window,a.single_ray):
        if a.edge and a.edge!=edge:
            continue
        config = parse_trial(args)
        if a.capture and not (STORE/args[0]).exists():
            if disk_usage(STORE).free<12*1024**3:
                raise RuntimeError('less than 12 GiB free')
            run_trial(args,scheduled=False)
        result = dict(tag=args[0],edge=edge,rays_per_pixel=config.grid**2,**measure(args,edge,base,settings))
        print(result,flush=True)
        results.append(result)
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'transport.csv',results)


if __name__=='__main__':
    main()
