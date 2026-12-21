"""Calibrate the numerical shutter implementation with separately rendered temporal samples."""
from sequence import record,validate_exposures,exposure
import sys
ID='shutter'
WIDTH=72.0
SUBJECTS=[('A320neo',11.04),('C172P',28.48)]
EDGE=1152

def plan():
    times=[];rows=[];clips=[]
    for key,t in SUBJECTS:
        first=len(times)
        def add(at,e):
            times.append(at)
            rows.append(e)
        for j in range(9):
            add(t+(j-4)*WIDTH*.001/9,exposure())
        for n in (3,5,9,15):
            add(t,exposure(WIDTH,n))
        add(t,exposure(4,3))
        add(t,exposure(16,5))
        for seed in [707,901,707]:
            add(t,exposure(0,1,1150,3,seed))
        add(t,exposure(16,5,1150,3,707))
        add(t,exposure())
        clips.append(dict(first=first,frames=len(times)-first,subject=key,center_s=t))
    return times,rows,clips

if __name__=='__main__':
    times,rows,clips=plan()
    print(len(times),'frames',validate_exposures(times,EDGE,rows),'subframes')
    if '--record' in sys.argv:
        record(times,EDGE,2048,ID,clips,grid=2,exposures=rows)
    else:
        from check_exposure import audit
        audit()
