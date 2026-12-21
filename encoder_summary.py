"""Join capture and recorder timing with measured output playback continuity."""
from itertools import groupby
from pathlib import Path
from night_report import ROOT,read,export
def summarize():
    rows=[]
    for f in sorted(ROOT.glob('*/*/encoder.json')):
        if not all((f.parent/k).is_file() for k in ('trial.json','film.json')):continue
        record=read(f);film=read(f.parent/'film.json');s=read(f.parent/'trial.json')['stats']
        n=film['frames']
        assert len(film['serials'])==n and record['packets']==s['n']
        streak=[sum(1 for _ in frames) for index,frames in groupby(film['serials'])]
        assert len(streak)==film['distinct_source_frames']
        assert n-len(streak)==film['held_slots']
        row=dict(run=f.parent.parent.name,take=f.parent.name,primed=record['primed'],
            parallel=record.get('parallel',False),composed=record.get('composed',''),
            compose_p50_ms=record.get('p50_compose_ms',''),compose_p95_ms=record.get('p95_compose_ms',''),
            warmup_ms=record['warmup_ms'],live_fps=s['delivery_fps'],first_transfer_ms=record['first_write_ms'],
            peak_transfer_ms=record['slowest_write_ms'],peak_transfer_frame=record['slowest_index'],
            max_queue_wait_ms=record['max_queue_wait_ms'],peak_queue_size=record['peak_depth'],
            queue_slots=record['queue_slots'],missed=s['skipped'],max_gap_ms=s['max_gap_ms'],
            held_percent=100*film['held_slots']/n,max_display_ms=1000*max(streak)/film['output_fps'])
        rows.append({k:round(v,3) if isinstance(v,float) else v for k,v in row.items()})
    export('encoder.csv',rows)
    return rows
if __name__=='__main__':
    for row in summarize()[-12:]:print(row['run'],row['primed'],row['first_transfer_ms'],row['max_display_ms'],row['missed'])
