"""Bounded frame selection for live review. Only uses already received samples.
This is a simulation on separate capture logs. It does not measure display hardware.
"""
from paced_preview import Playout
from night_report import ROOT,export,read
from types import SimpleNamespace
import numpy as np

class Reserved(Playout):
    def __init__(self,hz,delay_ms,edge=768,reserve=.50):
        super().__init__(hz,delay_ms,edge)
        self.extra=reserve
    def select(self,now):
        if self.due is not None and now<self.due:return None
        if not self.current or not self.pending:return super().select(now)
        # Pick the first frame after a stall, then skip only when the successor
        # is also old enough to keep a short reserve. Never wait for future frames.
        gate=now-self.delay
        if self.pending[0].captured>gate:return super().select(now)
        margin=self.period*self.extra
        if len(self.pending)>1 and self.pending[1].captured<=gate-margin:
            limit=gate-margin
        else:
            limit=self.pending[0].captured
        original=self.delay
        try:
            self.delay=max(original,now-limit-1.e-9)
            return super().select(now)
        finally:self.delay=original

def test_trace(data,hz,delay,policy,edge):
    cap,_,arrive=data.T[:3]
    assert np.all(np.diff(cap)>0) and np.all(np.diff(arrive)>0)
    frames=[SimpleNamespace(captured=c,received=a,serial=i) for i,(c,a) in enumerate(zip(cap,arrive))]
    n=int((arrive[-1]-arrive[0]-2)*hz)
    assert n>1
    results=[]
    for phase in np.arange(12)/12.:
        p=Playout(hz,delay,edge) if not policy else Reserved(hz,delay,edge,policy)
        live=Playout(hz,delay,edge,policy)
        i=0
        history=[]
        for t in arrive[0]+.35+(np.arange(n+round(hz*.5))+phase)*(1./hz+1.e-10):
            while i<len(frames) and arrive[i]<=t:
                p.add(frames[i]);live.add(frames[i]);i+=1
            f=p.select(t)
            assert live.select(t) is f
            assert f and f.received<=t and t-f.captured>=delay*.001-1.e-7
            history.append((t,f.captured))
        ticks,selected=np.array(history[-n:]).T
        dt=np.diff(selected)
        assert dt.min()>=0 and p.skips==0
        results.append([100*np.mean(dt==0),1000*np.percentile(ticks-selected,95),
            1000*np.mean(ticks-selected),1000*np.mean(abs(dt-1/hz)),1000*np.percentile(abs(dt-1/hz),95)])
    return {k:round(float(v),3) for k,v in zip(('hold_pct','age95_ms','age_mean_ms','motion_mae_ms','motion_p95_ms'),np.mean(results,axis=0))}

def run():
    rows=[]
    for d,hz,delay in [('D4_ring768',24,90),('D4_ring1024',20,145),('D4_paired',30,50)]:
        root=ROOT/d
        if read(root/'state.json',{}).get('stage')!='complete':continue
        for file in root.glob('*/timestamps.csv'):
            t=np.loadtxt(file,delimiter=',',skiprows=1)
            for lag,extra in [(0,0),(delay,0),(delay,.33),(delay,.5),(delay,.75),(delay,1),
                              (delay-15,.75),(delay-20,1)]:
                result=test_trace(t,hz,lag,extra,read(root/'request.json')['edge'])
                rows.append(dict(run=d,case=file.parent.name,hz=hz,delay=lag,reserve=extra,**result))
        for params in dict.fromkeys((r['delay'],r['reserve']) for r in rows if r['run']==d):
            a=[r for r in rows if r['run']==d and (r['delay'],r['reserve'])==params]
            print(d,*params,*[round(float(np.mean([x[k] for x in a])),2) for k in result])
    if rows:export('preview_schedule.csv',rows)

if __name__=='__main__':
    x=np.arange(320)/30.
    data=np.column_stack((x,x+.052,x+.06))
    assert test_trace(data,30,65,.5,768)['hold_pct']==0
    run()
