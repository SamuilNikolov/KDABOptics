"""Benchmark the live preview up to the point a frame is ready for display.
No UI or encoder. Measurements include the ordered reader and the credit strip.
"""
from time import perf_counter
from pathlib import Path
import numpy as np
from paced_preview import PacedPreview
from preview_credits import Footer
from weather_studio import image_gate
from night_report import ROOT,export,read
from sitegeo import save_json

def record(sub,hz,ms,seconds,index,steady,reserve=0.):
    data=[]
    footer=Footer()
    start=None
    end=perf_counter()+seconds+15
    with PacedPreview(sub,hz,ms,sub.width//3,reserve) as paced:
        p=paced.plan
        while perf_counter()<end:
            f=paced.read(3)
            picked=perf_counter()
            m=f.meta
            if not m['settled'] or m['rate']!=1:continue
            assert m['hybrid_ready'] and m['map_credits'] and not m['rejected']
            if steady:assert m['site_settled']
            img=footer.apply(image_gate(f,index),m)
            ready=perf_counter()
            if start is None:start=ready
            if ready-start<1.0:continue
            assert img.shape[0]>0 and picked-f.captured>=ms*.001-1e-6
            data.append([f.serial,f.captured,f.published,f.received,picked,ready,m['time_s'],p.skips,p.evicted])
            if ready-data[0][5]>=seconds:break
        else:raise TimeoutError('preview trial incomplete')
    return np.asarray(data)

def evaluate(data,hz,delay):
    serial,cap,pub,rx,pick,ready,clock,skip,evict=data.T
    span=ready[-1]-ready[0]
    cap_delta=np.diff(cap)
    assert len(serial)>=2 and span>0 and np.all(np.diff(serial)>=0) and np.all(np.diff(ready)>0)
    assert np.all((pub>=cap)&(rx>=pub-.001)&(pick>=rx)&(ready>=pick))
    assert np.all((np.diff(serial)==0)==(cap_delta==0))
    assert np.min(pick-cap)>=delay*.001-1e-6
    assert abs((clock[-1]-clock[0])/(cap[-1]-cap[0])-1.)<.01
    p95=lambda x:round(float(np.percentile(x*1000,95)),3)
    return dict(target_hz=hz,delay_ms=delay,presented=len(serial),missed_ticks=int(skip[-1]-skip[0]),
        evicted=int(evict[-1]-evict[0]),hold_count=int((cap_delta==0).sum()),
        hold_pct=round(float(100*(cap_delta==0).mean()),3),output_hz=round((len(serial)-1)/span,3),
        distinct_hz=round(float((cap_delta>0).sum())/span,3),
        p95_age_ms=p95(ready-cap),p95_compose_ms=p95(ready-pick),
        p95_gap_ms=p95(np.diff(ready)),p95_step_error_ms=p95(abs(cap_delta-1/hz)))

def preview_trial(a,sub,path,t,n):
    from overnight import replay
    hz,delay=a.preview_test
    results=[]
    alternative=getattr(a,'preview_reserve',None) or 0
    for ms in ([alternative,delay] if n%2==0 else [delay,alternative]):
        reserve=.75 if alternative and ms==alternative else 0.
        replay(t-a.duration*.5-1,1)
        data=record(sub,hz,ms,a.duration,0 if a.active==6 else 1,a.steady_site,reserve)
        np.savetxt(path/f'display_{ms}.csv',data,delimiter=',',fmt='%.9f',
            header='serial,capture,publish,receive,pick,ready,scene_s,missed,evicted',comments='')
        results.append(dict(reserve=reserve,**evaluate(data,hz,ms)))
    save_json(path/'display.json',results)

def audit():
    rows=[]
    for d in sorted(ROOT.glob('D[45]_*')):
        if read(d/'state.json',{}).get('stage')!='complete':continue
        req=read(d/'request.json')
        for folder in sorted(d.glob('0*')):
            for summary in read(folder/'display.json'):
                ms=summary['delay_ms']
                data=np.loadtxt(folder/f'display_{ms}.csv',delimiter=',',skiprows=1)
                sample=evaluate(data,summary['target_hz'],ms)
                for k,v in sample.items():assert abs(v-summary[k])<.0011
                rows.append(dict(run=d.name,case=folder.name,active=req['active'],edge=req['edge'],reserve=summary.get('reserve',0),**sample))
    if rows:
        export('live_preview.csv',rows)
        groups=[]
        for key in sorted({(r['run'],r['delay_ms']) for r in rows}):
            trials=[r for r in rows if (r['run'],r['delay_ms'])==key]
            assert len(trials)==3 and len({r['reserve'] for r in trials})==1
            all_samples=[np.loadtxt(ROOT/r['run']/r['case']/f"display_{r['delay_ms']}.csv",delimiter=',',skiprows=1) for r in trials]
            steps=np.concatenate([np.diff(a[:,1]) for a in all_samples])
            ages=np.concatenate([a[:,5]-a[:,1] for a in all_samples])
            target=trials[0]['target_hz']
            elapsed=sum(a[-1,5]-a[0,5] for a in all_samples)
            groups.append(dict(run=key[0],min_delay_ms=key[1],target_hz=target,reserve=trials[0]['reserve'],
                steps=len(steps),held=int((steps==0).sum()),held_pct=round(100*float((steps==0).mean()),3),
                fresh_hz=round(float((steps>0).sum())/elapsed,3),
                p95_ready_age_ms=round(1000*float(np.percentile(ages,95)),2),
                p95_step_error_ms=round(1000*float(np.percentile(abs(steps-1/target),95)),2),
                skipped_ticks=sum(r['missed_ticks'] for r in trials)))
        export('preview_summary.csv',groups)
    return rows
if __name__=='__main__':
    for row in audit():print(*row.values())
