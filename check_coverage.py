"""Repeatable archive invariants. No recapture, model fitting or parameter search."""
from coverage_report import methods,out,collect
from sitegeo import read_json,np
from runway_pair import ready

def check():
    results=collect()
    for key,v in results.items():
        folder=out/key
        assert v['confirmed']<=v['available']<=450 and v['offset_alert_clips']<=30
        run=read_json(folder/'run.json')
        producer=run['producer']
        assert producer['published']+producer['dropped']+producer['pending']==producer['requested']
        last=-1
        for i,episode in enumerate(v['episodes']):
            raw=read_json(folder/f'{i:02d}.json')
            summary=read_json(folder/f'{i:02d}.score.json')
            cams=raw['calibration']['cameras']
            assert len(cams)==6
            if key in ('direct','pair'):assert ready(raw['calibration'],key=='direct')
            else:assert all(c['fov']==190 and not c.get('direct') for c in cams.values())
            assert len(raw['rows'])==30 and len(summary['matching'])==23
            assert all(r['serial']>last and 'aircraft' not in r and 'reports' not in r for r in raw['rows'])
            last=raw['rows'][-1]['serial']
            assert all(a['serial']+1+b['skip']==b['serial'] for a,b in zip(raw['rows'],raw['rows'][1:]))
            before,after=summary['nominal'],summary['shifted']
            assert len(before)==len(after)==15 and before[:3]==after[:3]
            assert sum(row['state']=='measured' for row in before)==episode['monitor_frames']
            assert episode['alert']==any(row['active'] for row in after[3:])
            for a,b in zip(before,after):
                assert a['state']==b['state'] and a['views']==b['views']
                for left,right in zip(a['per_lens'],b['per_lens'],strict=True):
                    for field in ('camera','track','observed_px','votes'):
                        assert left[field]==right[field]
        print(key,'900 frames, 450 comparisons, preserved visual tracks across paired report conditions')
    for key in ['direct','pair']:
        report=read_json(out/key/'alignment.json')
        assert report['abs_px'][0]<.65 and np.linalg.norm(report['shift_px'])<.3
if __name__=='__main__':check()
