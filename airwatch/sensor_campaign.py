"""Run three single-camera approaches sequentially against one fixed baseline."""
import argparse
from datetime import datetime
import os
import shutil
import subprocess
import sys

from .weather_campaign import lock,now
from .weather_data import ROOT
from .material_trials import AIRFRAMES,PASSES


def stages(prefix,edge,actor,phase,seed,previous):
    suffix = str(seed)
    net = ['--weights',str(ROOT/('Robust'+suffix)/'detail.onnx'),
           '--segment',str(ROOT/('Edge'+suffix)/'mask.onnx'),
           '--outline',str(ROOT/('TrafficMix'+suffix)/'outline.onnx'),
           '--pair',str(ROOT/('Standard'+suffix)/'mask.onnx'),str(ROOT/('Standard'+suffix)/'outline.onnx'),
           '--history','6','--recheck','--clutter-check','--sweep','rank','--crop-mode','polarity','--backend','cpu']
    clips = ['--actors',actor,'--phases',phase,'--edge',str(edge),'--stepped','--hz','30','--skew-ms','2']
    yield ['material_cadence','--check',*clips]
    runs = ['TrafficStep'+suffix,*previous]
    for tag,opts in [('Step',[]),('Norm',['--normalize']),('Rank',['--reference-sweep'])]:
        name = prefix+tag+suffix
        runs.append(name)
        yield ['material_cadence',name,*clips,*net,'--save','--reference-gates',*opts]
    yield ['sensor_delta',prefix+'Compare'+suffix,*runs,'--actor',actor,'--phase',phase]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('prefix')
    p.add_argument('--actor',choices=AIRFRAMES,default='DA62')
    p.add_argument('--phase',choices=PASSES,default='departure')
    p.add_argument('--seed',type=int,default=811)
    p.add_argument('--edge',type=int,choices=(1536,1920),default=1920)
    p.add_argument('--previous',nargs='+',default=[])
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if (not all(s.isidentifier() for s in [a.prefix,*a.previous]) or a.until.tzinfo is None
            or not 0<(a.until-now()).total_seconds()<=86400):
        p.error('use identifiers and a deadline within the next day')
    env = dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    jobs = list(stages(a.prefix,a.edge,a.actor,a.phase,a.seed,a.previous))
    with lock('sensor_campaign.lock'):
        for name in ['TrafficStep'+str(a.seed),*a.previous]:
            if not (ROOT/name/'matched.csv').exists():
                raise FileNotFoundError(name)
        for job in jobs[1:]:
            if (ROOT/job[1]).exists():
                raise FileExistsError(job[1])
        for job in jobs:
            if now()>=a.until:
                raise TimeoutError('stopping before '+job[1])
            if shutil.disk_usage(ROOT).free<10*1024**3:
                raise RuntimeError('less than 10 GiB free')
            print(now(),'starting',job[1],flush=True)
            subprocess.run([sys.executable,'-u','-m','airwatch.'+job[0],*job[1:]],env=env,
                           stdin=subprocess.DEVNULL,check=True,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|
                                         getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
            print(now(),'finished',job[1],flush=True)


if __name__=='__main__':
    main()
