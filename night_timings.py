"""Pool repeat trials by exact request. Only timing-only takes, never filmed runs."""
import numpy as np
from night_report import ROOT,read,export

def trace(t,stats):
    """Serial gaps are internal to the measured window. GPU skips are a separate producer counter."""
    cap,pub,rcv,scene,serial,tick=t.T
    assert np.all(np.diff(serial)>0) and np.all(np.diff(tick)>0)
    assert np.all(cap<=pub) and np.all(pub<=rcv+.001)
    miss=np.diff(serial).astype(np.int64)-1
    assert miss.sum()==stats['skipped']
    lost=np.flatnonzero(miss)
    # Emulate an independent sample-and-hold display at several refresh phases.
    # Omit the first and last partial seconds to exclude endpoint artifacts.
    holds=[];ages=[]
    for phase in np.arange(16)/16:
        clock=rcv[0]+1+np.arange(phase,(rcv[-1]-rcv[0]-2)*30)/30
        idx=np.searchsorted(rcv,clock,side='right')-1
        holds.append(100*np.mean(np.diff(idx)==0))
        ages.extend((clock-cap[idx])*1000)
    return dict(received=len(t),published_span=int(serial[-1]-serial[0]+1),
        fps=round(stats['delivery_fps'],3),producer_fps=round(stats['producer_fps'],3),
        gpu_skips=stats['gpu_skips'],missed=int(miss.sum()),gap_events=len(lost),
        max_serial_loss=int(miss.max()),first_loss_s=round(rcv[lost[0]+1]-rcv[0],3) if len(lost) else '',
        last_loss_s=round(rcv[lost[-1]+1]-rcv[0],3) if len(lost) else '',
        p95_capture_to_publish_ms=round(np.percentile(pub-cap,95)*1000,3),
        p95_publish_to_receive_ms=round(np.percentile(rcv-pub,95)*1000,3),
        p95_age_ms=round(stats['p95_age_ms'],3),publish_pairs_under_5ms=int((np.diff(pub)<.005).sum()),
        longest_receive_gap_ms=round(np.diff(rcv).max()*1000,3),
        estimated_30hz_hold_pct=round(float(np.mean(holds)),3),
        estimated_30hz_p95_age_ms=round(np.percentile(ages,95),3))

def rates():
    out=[];traces=[]
    for d in sorted(ROOT.iterdir()):
        if not d.is_dir() or read(d/'state.json',{}).get('stage')!='complete':continue
        req=read(d/'request.json',{})
        if req.get('program') not in ('latency','rigbench') or req.get('offline'):continue
        bench=read(d/'bench.json')
        if len(bench)!=3:continue
        policy='ordered' if '--ordered' in req['arguments'] else 'latest'
        gaps=[];ages=[];speed=[];fps=[];frames=skips=0
        for take,stats in bench.items():
            t=np.loadtxt(d/take/'timestamps.csv',skiprows=1,delimiter=',')
            assert len(t)==stats['n'] and not (d/take/'film.json').exists()
            assert np.all(np.diff(t[:,2])>0)
            traces.append(dict(run=d.name,take=take,policy=policy,**trace(t,stats)))
            gaps.extend(np.diff(t[:,2])*1000)
            ages.extend((t[:,2]-t[:,0])*1000)
            fps.append(stats['delivery_fps']);speed.append(stats['wall_speed'])
            skips+=stats['skipped'];frames+=len(t)
        out.append(dict(run=d.name,cameras=req['active'],program=req['program'],edge=req['edge'],cube=req['cube'],
            grid=req['grid'],transfer='compact' if '--compact' in req['arguments'] else 'full',policy=policy,
            gpu_skips=sum(v['gpu_skips'] for v in bench.values()),
            median_producer_fps=round(float(np.median([v['producer_fps'] for v in bench.values()])),3),
            received=frames,skipped=skips,min_fps=round(min(fps),3),median_fps=round(float(np.median(fps)),3),
            max_fps=round(max(fps),3),speed_min=round(min(speed),5),speed_max=round(max(speed),5),
            p50_age_ms=round(float(np.median(ages)),3),p95_age_ms=round(float(np.percentile(ages,95)),3),
            p95_gap_ms=round(float(np.percentile(gaps,95)),3),p99_gap_ms=round(float(np.percentile(gaps,99)),3),
            gap_over_50ms_pct=round(100*float(np.mean(np.asarray(gaps)>50)),4)))
    export('timing_summary.csv',out)
    export('delivery.csv',traces)
    return out
if __name__=='__main__':
    for row in rates():print(row['run'],row['median_fps'],row['p95_age_ms'])
