"""One ordered training and evaluation queue for a secondary-view ablation."""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime

from .weather_campaign import lock,now
from .weather_data import ROOT


def stages(seed,tag,rate,polarity=False):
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
    options = ['--polarity-control','TrafficMix'+suffix] if polarity else []
    yield ['traffic_head',head,'Balanced'+suffix,'Edge'+suffix,'--fraction',str(rate),*options]
    if polarity:
        settings = ['--stepped','--hz','30','--skew-ms','2','--reference-gates','--save',*nets]
        yield ['material_cadence','HD'+tag,'--edge','1920','--phases','departure',*settings]
        yield ['material_cadence','Paint'+tag,*settings]
        yield ['material_report','PaintDelta'+tag,'TrafficStep'+suffix,'Paint'+tag,'--direct']
    yield ['score','--name','weather/'+run,'--stride','1','--save',*nets,*groups]
    yield ['track_audit','--name','weather/'+run]
    baseline = ('TrafficReplayMix' if polarity else 'MovingSix')+suffix
    yield ['replay_delta','TrafficDelta'+tag,baseline,run,*groups]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tag')
    p.add_argument('--seed',type=int,default=811)
    p.add_argument('--fraction',type=float,default=.25)
    p.add_argument('--polarity',action='store_true',help='match mask preprocessing to the polarity replay')
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if (not a.tag.isalnum() or not 0<a.fraction<=.5 or a.until.tzinfo is None
            or not 0<(a.until-now()).total_seconds()<=86400):
        p.error('use an alphanumeric tag, valid fraction and a deadline within 24 h')
    env = dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    with lock('traffic_campaign.lock'):
        baseline = ('TrafficReplayMix' if a.polarity else 'MovingSix')+str(a.seed)
        if not (ROOT/baseline/'tracks.csv').exists():
            raise ValueError('score and audit the matching baseline first')
        if a.polarity:
            for prefix in ('HD','Paint','PaintDelta','TrafficReplay'):
                if (ROOT/(prefix+a.tag)).exists():
                    raise FileExistsError('choose an unused experiment tag')
        if (ROOT/('TrafficDelta'+a.tag)).exists():
            raise FileExistsError('comparison already exists')
        for stage in stages(a.seed,a.tag,a.fraction,a.polarity):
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
