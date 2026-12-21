"""Replay actual camera arrival times against a fixed refresh clock. No frame synthesis."""
import numpy as np
from night_report import ROOT,export,read

def playback(trace, hz, delay_ms):
    # Do not use a future image, even when the requested playout time
    # exceeds the age of the freshest available capture.
    cap,_,arrival=trace.T[:3]
    assert np.all(np.diff(arrival)>0) and np.all(np.diff(cap)>0)
    n=int((arrival[-1]-arrival[0]-2)*hz)
    assert n>0
    clock=arrival[0]+1+(np.arange(n)[None,:]+np.arange(16)[:,None]/16)/hz
    last=np.searchsorted(arrival,clock,side='right')-1
    requested=np.searchsorted(cap,clock-delay_ms/1000,side='right')-1
    pick=np.minimum(last,requested)
    assert pick.min()>=0 and (arrival[pick]<=clock).all()
    age=(clock-cap[pick])*1000
    step=1000*np.diff(cap[pick],axis=1)
    assert step.min()>=0 and age.min()>=delay_ms-1e-6
    repeat=(step==0).mean(axis=1)*100
    return dict(hold_pct=round(float(repeat.mean()),3),
        worst_phase_hold_pct=round(float(repeat.max()),3),
        unavailable_pct=round(float((last<requested).mean()*100),3),
        p50_age_ms=round(float(np.median(age)),2),
        p95_age_ms=round(float(np.percentile(age,95)),2),
        p95_abs_motion_timing_error_ms=round(float(np.percentile(abs(step-1000/hz),95)),2))

def run():
    rows=[]
    for d in sorted(ROOT.glob('D_burst*')):
        if read(d/'state.json',{}).get('stage')!='complete':continue
        policy='ordered' if '--ordered' in read(d/'request.json')['arguments'] else 'latest'
        for take in read(d/'bench.json'):
            t=np.loadtxt(d/take/'timestamps.csv',delimiter=',',skiprows=1)
            for hz in [24,25,30]:
                for delay in [0,60,75,90,105,120]:
                    rows.append(dict(run=d.name,take=take,policy=policy,hz=hz,
                        delay_ms=delay,**playback(t,hz,delay)))
    export('display_timing.csv',rows)
    for run in sorted(set(r['run'] for r in rows)):
        for hz in (24,30):
            for delay in (0,90,105):
                subset=[r for r in rows if r['run']==run and r['delay_ms']==delay and r['hz']==hz]
                print(run,subset[0]['policy'],hz,delay,*[round(float(np.mean([r[k] for r in subset])),2)
                    for k in ['hold_pct','p95_age_ms','p95_abs_motion_timing_error_ms']])

if __name__=='__main__':
    # Synthetic perfect camera and deliberately late arrivals.
    cap=np.arange(600,dtype=float)/30
    test=np.column_stack((cap,cap,cap+.06))
    assert playback(test,30,75)['hold_pct']==0
    test[1::2,2]+=.028
    assert playback(test,30,0)['hold_pct']>30 and playback(test,30,90)['hold_pct']==0
    run()
