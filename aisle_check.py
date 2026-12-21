"""Projected ground band measurements in the actual six-eye captures.
Include any local obstruction or shadow at the sample. No segmentation.
"""
from night_report import ROOT,read,export
from ground import Ground
from campus import local
from solar_check import lens_of,load,np,cv2
import sys

def targets():
    ground=Ground()
    u,v=np.meshgrid(np.arange(-10,62,.15),np.arange(-21.6,-15.6,.15))
    for region,sel in [('aisle',(abs(u-38)>4)&(abs(u-21)>3)),
                       ('east',u>44),('west',u<15)]:
        xy=local(np.stack([u[sel],v[sel]],1))
        yield region,np.column_stack([xy,ground.z(xy)])
def compare(paths):
    trials=[read(p/'trial.json') for p in paths]
    rows=[]
    zones=list(targets())
    for eye in (1,2):
        lens=lens_of(trials[0],eye)
        frames=[load(p,eye,lens.h) for p in paths]
        for t in trials[1:]:
            q=lens_of(t,eye)
            assert np.allclose(q.eye,lens.eye) and np.allclose(q.R,lens.R)
            assert q.f==lens.f and q.w==lens.w
        for region,pts in zones:
            uv,ok=lens.project(pts)
            x,y=np.unique(np.rint(uv[ok]).astype(int),axis=0).T
            if len(x)<200:continue
            base=frames[0][y,x]
            for p,t,frame in zip(paths,trials,frames):
                a=frame[y,x]
                rows.append(dict(run=p.parent.name,eye=eye,region=region,pixels=len(a),
                    luma=round(float(np.median(a)),3),p10=round(float(np.percentile(a,10)),3),
                    p90=round(float(np.percentile(a,90)),3),difference=round(float(np.abs(a-base).mean()),3),
                    fps=round(t['stats']['delivery_fps'],2)))
    return rows
if __name__=='__main__':
    if '--test' in sys.argv:
        rows=compare([ROOT/'N3_eye768_0/00_B739_ring']*2)
        assert rows and all(x['difference']==0 for x in rows)
    else:
        rows=[]
        for time in (2050,1450):
            dirs=[ROOT/f'H5_strip{i}_{time}' for i in range(3)]
            if all(read(d/'state.json',{}).get('stage')=='complete' for d in dirs):
                rows.extend(compare([d/'00_B739_ring' for d in dirs]))
        if rows:export('aisle_check.csv',rows)
    for x in rows:
        if x['region']=='aisle':print(*x.values())
