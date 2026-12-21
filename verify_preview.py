"""Compare the real preview scheduling rules against a direct trace lookup."""
from paced_preview import Playout,PacedPreview
from types import SimpleNamespace
from night_report import ROOT
import numpy as np
import time

def check():
    count=0
    for file in ROOT.glob('D_burst*/0*/timestamps.csv'):
        cap,_,arrival=np.loadtxt(file,delimiter=',',skiprows=1).T[:3]
        for hz in (24,30):
            for delay in (0,90,105):
                p=Playout(hz,delay)
                i=0
                clock=arrival[0]
                while clock<arrival[-1]:
                    while i<len(cap) and arrival[i]<=clock:
                        p.add(SimpleNamespace(captured=cap[i],idx=i))
                        i+=1
                    pick=p.select(clock)
                    k=min(i,np.searchsorted(cap,clock-p.delay,side='right'))-1
                    assert (pick is None and k<0) or pick.idx==k
                    assert p.select(clock+.0001) is None
                    count+=1
                    clock=p.due if p.due is not None else clock+p.period
                assert p.evicted==0 and p.skips==0
    assert count>0
    print(count,'preview choices checked against arrival timestamps')

def verify_reserve():
    count=0
    for file in ROOT.glob('D_burst*/0*/timestamps.csv'):
        cap,_,arrival=np.loadtxt(file,delimiter=',',skiprows=1).T[:3]
        for hz,delay,edge in [(24,75,768),(20,125,1024)]:
            p=Playout(hz,delay,edge,.75)
            i=0
            last=-1
            clock=arrival[0]
            while clock<arrival[-1]:
                while i<len(cap) and arrival[i]<=clock:
                    p.add(SimpleNamespace(captured=cap[i],idx=i))
                    i+=1
                eligible=min(i,np.searchsorted(cap,clock-p.delay,side='right'))-1
                older=min(i,np.searchsorted(cap,clock-p.delay-.75/hz,side='right'))-1
                wanted=eligible if last<0 else min(eligible,max(last+1,older))
                pick=p.select(clock)
                assert (-1 if pick is None else pick.idx)==wanted
                assert wanted>=last
                if pick is not None:assert clock-pick.captured>=delay/1000.-1e-7
                count+=1
                last=wanted
                clock=p.due if p.due is not None else clock+p.period
            assert p.evicted==p.skips==0
    assert count>0
    print(count,'reserve selections checked against source timing')

class Fake:
    latest=True
    def read(self,timeout):
        time.sleep(.006)
        return SimpleNamespace(captured=time.perf_counter())

if __name__=='__main__':
    for edge in [512,768,1024,1280,1536]:
        plan=Playout(24,90,edge)
        assert (plan.pending.maxlen+1)*edge*edge*18<=256*1024**2
    check()
    verify_reserve()
    sub=Fake()
    with PacedPreview(sub,30,40) as pre:
        for _ in range(12):
            f=pre.read()
            assert time.perf_counter()-f.captured>=.04
    assert sub.latest and not pre.worker.is_alive()
    print('ordered read and shutdown passed')
