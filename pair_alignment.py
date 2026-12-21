"""Numerical checks of independently rendered static scenery at two different optical axes."""
from optics import lens_from_record
from study_images import lens_image,image
from sitegeo import np,read_json,save_json
from range_score import out
from runway_pair import ready,approach
import cv2,sys

def registration(source,target,mask):
    a,b=(cv2.cvtColor(x,cv2.COLOR_BGR2GRAY) for x in (source,target))
    mask=cv2.erode(mask.astype('B'),np.ones((33,33),'B'))
    corners=cv2.goodFeaturesToTrack(a,500,.005,12,mask=mask)
    end,good,error=cv2.calcOpticalFlowPyrLK(a,b,corners,None,winSize=(21,21),maxLevel=1)
    shifts=end.reshape(-1,2)-corners.reshape(-1,2)
    dx=shifts[good.ravel()>0]
    assert len(dx)>80
    r=np.linalg.norm(dx,axis=1)
    return dict(features=len(dx),shift_px=np.median(dx,axis=0).tolist(),abs_px=np.percentile(r,[50,90,95,99]).tolist(),
                residual_mean=float(cv2.absdiff(a,b)[mask>0].mean()))

def evaluate(name):
    src=out/name if name!='approach' else out.parent/'Approach'
    config=read_json(src/'00.json')['calibration']
    if name=='approach':assert ready(config,True,approach)
    else:assert ready(config,name=='direct')
    edge=config['edge']
    left,right=(lens_from_record(config,i) for i in [0,5])
    y,x=np.mgrid[:edge,:edge]
    ray,valid=left.rays(np.stack([x,y],axis=2))
    dest,inside=right.project(left.eye+ray*1000.)
    pair=image(src/'00.png')[0]
    a,b=[lens_image(pair,i) for i in (0,5)]
    matched=cv2.remap(b,dest.astype('f'),None,cv2.INTER_LINEAR)
    mask=valid&inside
    stats=registration(a,matched,mask)
    diff=cv2.absdiff(a,matched)
    diff[~mask]=0
    sheet=np.hstack([a,matched,np.minimum(255,diff.astype('u2')*3).astype('B')])
    cv2.imencode('.png',cv2.resize(sheet[edge//3:2*edge//3],(1440,160),interpolation=cv2.INTER_AREA))[1].tofile(src/'Alignment.png')
    print(name,stats)
    save_json(src/'alignment.json',stats)
    assert stats['abs_px'][0]<.65 and np.linalg.norm(stats['shift_px'])<.3
if __name__=='__main__':
    for item in sys.argv[1:] or ['direct','pair']:
        assert item in ('direct','pair','approach')
        evaluate(item)
