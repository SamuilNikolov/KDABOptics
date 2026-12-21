"""Audit repeatability separately from the delivered video rate."""
from night_report import ROOT,OUT,read,export
from statistics import median
import csv

def validate():
    rows=[]
    for sync,prefix in enumerate(['I2_aa','I3_boundary1_','I3_boundary2_']):
        with (OUT/(prefix+'_weights.csv')).open(encoding='utf-8-sig') as f:
            fits=list(csv.DictReader(f))
        for count,ms in [(3,2),(5,5)]:
            run=prefix+f'{count}_{ms}'
            assert read(ROOT/run/'state.json')['stage']=='complete'
            for take in ('00_B739_outbound','01_DA42_outbound'):
                group=[r for r in fits if r['trial']==run and r['case']==take]
                assert len(group)==len({r['frame'] for r in group})==13
                directory=ROOT/run/take
                meta=read(directory/'trial.json')
                assert meta['shutter_samples']==count and meta['shutter_ms']==ms
                assert meta.get('sample_sync',0)==sync
                assert meta['lenses']['cam0']['electrons']==0
                film=read(directory/'film.json')
                errors=[float(r['max_weight_error']) for r in group]
                rows.append(dict(run=run,case=take,ms=ms,samples=count,sync=sync,
                    paused_frames=len(errors),max_weight_error=max(errors),
                    median_weight_error=median(errors),above_0_08=sum(x>.08 for x in errors),
                    live_fps=round(meta['stats']['delivery_fps'],2),
                    p95_ms=round(meta['stats']['p95_age_ms'],2),
                    film_frames=film['frames'],repeats=film['held_slots']))
    for sync in range(3):
        group=[x for x in rows if x['sync']==sync]
        print('sync',sync,'above 0.08',sum(x['above_0_08'] for x in group),
            'of',sum(x['paused_frames'] for x in group),'max error',max(x['max_weight_error'] for x in group))
        if sync:assert max(x['max_weight_error'] for x in group)<.01
    export('shutter_validation.csv',rows)
if __name__=='__main__':validate()
