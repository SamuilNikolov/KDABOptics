"""One ordered training and evaluation queue for a secondary-view ablation."""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime

from .weather_campaign import lock,now
from .weather_data import ROOT


def stages(seed,tag,rate):
    suffix = str(seed)
    head = 'Traffic'+tag
    run = 'TrafficReplay'+tag
    # Compare against the identical seed and full-frame settings. Only the
    # primary outline model changes. The second model keeps its original weights.
    nets = ['--weights',str(ROOT/('Robust'+suffix)/'detail.onnx'),
            '--segment',str(ROOT/('Edge'+suffix)/'mask.onnx'),
            '--outline',str(ROOT/head/'outline.onnx'),
            '--pair',str(ROOT/('Standard'+suffix)/'mask.onnx'),str(ROOT/('Standard'+suffix)/'outline.onnx'),
            '--history','6','--recheck','--clutter-check','--sweep','rank','--crop-mode','polarity','--backend','cpu']
    groups = ['--groups','WX_Heavy','M4','M6']
    yield ['traffic_cache']
    yield ['traffic_head',head,'Balanced'+suffix,'Edge'+suffix,'--fraction',str(rate)]
    yield ['score','--name','weather/'+run,'--stride','1','--save',*nets,*groups]
    yield ['track_audit','--name','weather/'+run]
    yield ['replay_delta','TrafficDelta'+tag,'MovingSix'+suffix,run,*groups]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tag')
    p.add_argument('--seed',type=int,default=811)
    p.add_argument('--fraction',type=float,default=.25)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if (not a.tag.isalnum() or not 0<a.fraction<=.5 or a.until.tzinfo is None
            or not 0<(a.until-now()).total_seconds()<=86400):
        p.error('use an alphanumeric tag, valid fraction and a deadline within 24 h')
    env = dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    with lock('traffic_campaign.lock'):
        if not (ROOT/('MovingSix'+str(a.seed))/'tracks.csv').exists():
            raise ValueError('score and audit the matching primary-only baseline first')
        if (ROOT/('TrafficDelta'+a.tag)).exists():
            raise FileExistsError('comparison already exists')
        for stage in stages(a.seed,a.tag,a.fraction):
            if now()>=a.until:
                print(now(),'time reached before',stage[0],flush=True)
                return
            if shutil.disk_usage(ROOT).free<10*1024**3:
                raise RuntimeError('less than 10 GiB free')
            print(now(),'starting',stage[0],flush=True)
            subprocess.run([sys.executable,'-u','-m','airwatch.'+stage[0],*stage[1:]],
                           env=env,check=True,stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|
                                         getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
            print(now(),'finished',stage[0],flush=True)


if __name__=='__main__':
    main()
