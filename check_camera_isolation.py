"""A single edited camera must never lend votes or image history to unaffected ones."""
import numpy as np,copy
from live_vision import Session
from sitegeo import llh,read_json
from optics import lens_from_record
from stream import Frame
from study_images import lens_image

def check(paired,stride,isolate=True):
    n=256
    initial=read_json('Results/Intrinsics/run.json')['samples'][0]['meta']
    initial.update(edge=n,settled=True,rate=1,running=True)
    for i in range(6):
        c=initial['cameras'][f'cam{i}']=initial['cameras']['cam0'].copy()
        c.update(cx=127.5,cy=127.5,fov=135.)
    lens=lens_from_record(initial,0)
    s=Session(['C172P'],lambda batch:[1.]*len(batch),history_stride=stride,paired_motion=paired,isolate_cameras=isolate)
    edit=7*stride+12
    stop=edit+5
    last=[]
    for i in range(stop+7*stride+3):
        m=copy.deepcopy(initial)
        m.update(frame=i,time_s=i/16)
        a=np.zeros((n*2,n*3,3),'uint8')
        x=51+i*2
        for k in range(6):lens_image(a,k)[119:122,x-1:x+2]=210
        if i>=edit:
            m['cameras']['cam0']['ev']=14+.2*(min(i,stop)-edit+1)
            if i<=stop:lens_image(a,0)[:]=np.random.default_rng(i).integers(0,256,(n,n,3),'uint8')
        def reports(t,stamp):
            lon,lat,h=llh(np.asarray([lens.eye+500*lens.rays([x,120])[0]]))[0]
            return {'C172P':dict(t=t,lon=lon,lat=lat,h=h)}
        row=s.step(Frame(i,0,i/16,i/16,i/16,m,a),reports)
        if i==edit-1:
            assert row['phase']=='monitoring' and row['tracks']['C172P']['views']==6
            last=row['tracks']['C172P']['per_lens']
        if i>=edit:
            if not isolate:
                assert s.epoch>1 and row['phase']=='warming'
                return
            current=row['tracks']['C172P']
            assert current['views']==current['locked']==5 and current['state']=='measured'
            assert s.epoch==1 and row['retired_cameras']==[0] and not row['alerts']
            assert [(v['camera'],v['track']) for v in last[1:]]==[(v['camera'],v['track']) for v in current['per_lens']]
            if i<stop+7*stride:
                assert row['warming_cameras']==[0]
                assert all(q['camera']!=0 and 0 not in q.get('support',[]) for q in row['objects'])
            else:
                assert row['warming_cameras']==[] and any(q['camera']==0 for q in row['objects'])
    m['weather']['sun_lux']+=1
    m['time_s']+=.0625
    r=s.step(Frame(i+1,0,i/16+.0625,0,0,m,a),reports)
    assert r['epoch']==2 and r['phase']=='warming' and not s.monitor.locks and not r['retired_cameras']
    print('PASS isolated lock continuity',paired,stride)
if __name__=='__main__':
    check(False,1,False)
    for paired,stride in [(False,1),(False,2),(False,3),(True,1)]:check(paired,stride)
