"""Local synthetic data exercising preview reader, footer and refresh timers."""
from types import SimpleNamespace
from time import perf_counter,sleep
from live_pacing import record,evaluate
import numpy as np

class MockFeed:
    latest=True
    width=768
    def __init__(self):
        self.serial=0
        self.start=perf_counter()
        self.image=np.zeros((512,768,3),np.uint8)
    def read(self,timeout):
        sleep(.015)
        self.serial+=1
        t=perf_counter()
        m=dict(hybrid_ready=True,map_credits='Example',settled=True,rejected=0,rate=1,site_settled=True,
            time_s=t-self.start,google_progress=100,cameras={'cam0':dict(height=144)})
        return SimpleNamespace(serial=self.serial,captured=t-.05,published=t-.001,received=t,bgr=self.image,meta=m)

if __name__=='__main__':
    sub=MockFeed()
    for i,lag in [(0,0),(1,90)]:
        rows=record(sub,24,lag,.55,i,True)
        result=evaluate(rows,24,lag)
        assert sub.latest
        assert result['presented']>6 and result['p95_age_ms']>=lag
        print('mock',i,lag,result['presented'],'views')
    # Replay a delivery fault where every other output holds a previous sample.
    seq=np.arange(120)
    t=seq/30.
    cap=(seq//2)*2./30.
    z=np.zeros_like(seq)
    recordset=np.column_stack((seq//2,cap,cap+.06,cap+.072,t+.09,t+.092,cap,z,z))
    result=evaluate(recordset,30,89)
    assert result['hold_count']==60 and abs(result['p95_compose_ms']-2)<.0001
    print('held frames and presentation lag checked')
