"""Compare both paired-training arms to the previous Edge811 baseline on saved decisions."""
import argparse
import json

from .contour_replay import ARMS,GROUPS,check_settings,digest,recipes
from .decision_timeline import rows
from .motion_delta import check_tracks,gather,paired_results
from .recordings import read
from .replay_delta import compare as weather_comparison
from .secondary_delta import compare as secondary_comparison
from .score import table
from .weather_data import ROOT


def paired_settings(base,arms,manifest,edge_hash):
    check_settings(arms,manifest)
    expected = dict(arms[0])
    baseline = dict(base)
    expected.pop('segment')
    if baseline.pop('segment')['sha256']!=edge_hash or baseline!=expected:
        raise ValueError('baseline mask or other processing settings differ')


def weather_settings(records):
    # The legacy weather replay used two OpenCV threads. Report both thread
    # counts and verify tracking, but do not interpret latency as a paired result.
    keys = ('actor','frames','stride','method','sweep','crop_mode','history_s','normalized',
            'recheck','clutter_check','startup_margin','retain','sustain','pair_mask','pair_head')
    result = {}
    for row in records:
        clip = row['clip']
        if (clip in result or not any(clip.startswith(g+'_') for g in GROUPS) or
                row.get('motion_scale') or row.get('half_detail') or row.get('runway')):
            raise ValueError('unexpected weather replay')
        result[clip] = tuple(row[k] for k in keys)
    if len(result)!=20:
        raise ValueError('incomplete weather set')
    return result


def report(name):
    manifest = recipes(name)
    if read(ROOT/(name+'Comparison')/'manifest.json')!=manifest:
        raise ValueError('paired model receipt changed')
    base = gather([ROOT/'SustainLand811',ROOT/'SustainHD811'],None)
    arms = [gather([ROOT/(name+arm+k) for k in ('Land','Departure')],None) for arm in ARMS]
    edge_hash = digest(ROOT/'Edge811/mask.onnx')
    paired_settings(base[0],[r[0] for r in arms],manifest,edge_hash)
    results = {k:[] for k in ('paint','clips','secondary','secondary_clips')}
    paths = [ROOT/'SustainWeather811',*(ROOT/(name+arm+'Weather') for arm in ARMS)]
    records = [list(rows(path,'summary.csv')) for path in paths]
    settings = weather_settings(records[0])
    threads = {path.name:sorted({int(r['opencv_threads']) for r in group})
               for path,group in zip(paths,records,strict=True)}
    for i,arm in enumerate(ARMS,1):
        if settings!=weather_settings(records[i]):
            raise ValueError('different weather settings or clips')
        for clip in sorted(settings):
            file = clip.replace('/','_')+'.json'
            check_tracks(read(paths[0]/file),read(paths[i]/file))
        paint,clips = paired_results(base,arms[i-1],dict(arm=arm))
        results['paint'].extend(paint)
        results['clips'].extend(clips)
        summary,detail = secondary_comparison(paths[0],paths[i])
        for key,group in [('secondary',summary),('secondary_clips',detail)]:
            results[key].extend(dict(r,arm=arm) for r in group)
    results['weather'] = [r for g in GROUPS for r in weather_comparison(paths,g)]
    return results,dict(experiment=name,baseline_mask=edge_hash,opencv_threads=threads,manifest=manifest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment')
    a = p.parse_args()
    if not a.experiment.isidentifier():
        p.error('expected local experiment name')
    results,meta = report(a.experiment)
    out = ROOT/(a.experiment+'Baseline')
    out.mkdir(exist_ok=False)
    for key,group in results.items():
        table(out/(key+'.csv'),group)
    (out/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    for r in results['paint']:
        print(r['arm'],r['actor'],r['phase'],'all finishes',r['base_all_correct'],r['variant_all_correct'],
              'wrong',r['base_wrong'],r['variant_wrong'])


if __name__=='__main__':
    main()
