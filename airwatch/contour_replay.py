"""Serial evaluation of paired foreground masks with the same downstream classifier."""
import argparse
from hashlib import sha256
import json
import math
import subprocess
import sys

from .decision_timeline import rows
from .motion_delta import check_tracks,gather,paired_results
from .recordings import MODELS,read
from .replay_delta import compare as weather_comparison
from .secondary_delta import compare as secondary_comparison
from .score import table
from .weather_data import ROOT,TRAIN,MODES

ARMS = ('Control','Contour')
GROUPS = ('WX_Heavy','M4','M6')
FIXED = ('Robust811/detail.onnx','TrafficMix811/outline.onnx','Standard811/mask.onnx',
         'Standard811/outline.onnx')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def recipes(name):
    """Verify both exports, shared training data and exactly one changed loss weight."""
    reference = None
    models = {}
    for arm in ARMS:
        folder = ROOT/(name+arm)
        config = read(folder/'segment.json')
        penalty = config.pop('consistency')
        history = config.pop('history')
        mask = config.pop('mask_sha256')
        if (config['experiment']!=name or config['policy']!='paired_edge'
                or config['kind']!='segment' or config['pairs_per_batch']!=16
                or tuple(config['groups'])!=TRAIN or tuple(config['modes'])!=MODES
                or not math.isfinite(penalty) or penalty<0 or (penalty==0)!=(arm=='Control')
                or len(history)!=config['epochs'] or not history
                or mask!=digest(folder/'mask.onnx')):
            raise ValueError('invalid paired training record or export')
        clips = config['clips']
        expected = {g+'_'+m for g in TRAIN for m in MODES}
        groups = [c.split('/')[0] for c in clips]
        if (len(set(clips))!=len(clips) or set(groups)!=expected
                or any(groups.count(group)!=len(MODELS) for group in expected)):
            raise ValueError('unexpected training clip set')
        for k in ('initial_sha256','batch_sha256'):
            if len(config[k])!=64 or any(c not in '0123456789abcdef' for c in config[k]):
                raise ValueError('missing provenance')
        if reference is not None and reference!=config:
            raise ValueError('inconsistent training data, initialization or schedule')
        reference = config
        models[arm] = dict(sha256=mask,consistency=penalty)
    return dict(training=reference,models=models,fixed={path:digest(ROOT/path) for path in FIXED})


def jobs(name):
    weights,outline,secondary,head = [str(ROOT/f) for f in FIXED]
    # Reverse arm order on alternate workloads so neither arm always runs first.
    for kind,arms in [('Land',ARMS),('Departure',ARMS[::-1]),('Weather',ARMS)]:
        for arm in arms:
            label = name+arm+kind
            args = ['--weights',weights,'--segment',str(ROOT/(name+arm)/'mask.onnx'),
                    '--outline',outline,'--pair',secondary,head,'--backend','cpu',
                    '--sweep','rank','--crop-mode','polarity','--history','6','--recheck',
                    '--clutter-check','--startup-margin','--retain','--sustain','--save']
            if kind=='Weather':
                yield label,'score',['--name','weather/'+label,'--groups',*GROUPS,'--stride','1',
                                     '--opencv-threads','1',*args]
                yield label,'track_audit',['--name','weather/'+label]
            else:
                phase = 'landing' if kind=='Land' else 'departure'
                yield label,'material_cadence',[label,'--stepped','--hz','30','--skew-ms','2',
                         '--edge','1920','--reference-gates','--phases',phase,*args]


def check_settings(configs,manifest):
    reference = None
    for arm,cfg in zip(ARMS,configs,strict=True):
        settings = dict(cfg)
        if settings.pop('segment')['sha256']!=manifest['models'][arm]['sha256']:
            raise ValueError('primary mask differs from trained artifact')
        weights = [cfg['weights'],cfg['outline'],*cfg['pair']]
        if [w['sha256'] for w in weights]!=[manifest['fixed'][key] for key in FIXED]:
            raise ValueError('frozen weights changed')
        if reference is not None and reference!=settings:
            raise ValueError('only the primary mask may change')
        reference = settings


def report(name,manifest):
    if recipes(name)!=manifest:
        raise ValueError('training artifact changed during evaluation')
    results = [gather([ROOT/(name+arm+k) for k in ('Land','Departure')],None) for arm in ARMS]
    check_settings([result[0] for result in results],manifest)
    totals,detail = paired_results(*results,dict(experiment=name))
    weather = [ROOT/(name+arm+'Weather') for arm in ARMS]
    all_clips = [{r['clip'] for r in rows(folder,'summary.csv')} for folder in weather]
    if not all_clips[0] or all_clips[0]!=all_clips[1]:
        raise ValueError('mismatched weather clips')
    for clip in sorted(all_clips[0]):
        file = clip.replace('/','_')+'.json'
        check_tracks(*(read(folder/file) for folder in weather))
    deltas = [r for g in GROUPS for r in weather_comparison(weather,g)]
    secondary,by_clip = secondary_comparison(*weather)
    out = ROOT/(name+'Comparison')
    out.mkdir(exist_ok=False)
    for file,data in [('paired',totals),('clips',detail),('weather',deltas),
                      ('secondary',secondary),('secondary_clips',by_clip)]:
        table(out/(file+'.csv'),data)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    for r in totals:
        print(r['actor'],r['phase'],'all finishes',r['base_all_correct'],r['variant_all_correct'],
              'wrong',r['base_wrong'],r['variant_wrong'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment')
    p.add_argument('--execute',action='store_true')
    a = p.parse_args()
    name = a.experiment
    if not name.isidentifier():
        p.error('use a local training experiment name')
    plan = list(jobs(name))
    if not a.execute:
        for label,module,_ in plan:
            print(module,label)
        return
    if any((ROOT/label).exists() for label in [name+'Comparison',*(k for k,_,_ in plan)]):
        p.error('a replay output already exists')
    manifest = recipes(name)
    for label,module,args in plan:
        print('Run',module,label,flush=True)
        subprocess.run([sys.executable,'-u','-m','airwatch.'+module,*args],check=True)
    report(name,manifest)


if __name__=='__main__':
    main()
