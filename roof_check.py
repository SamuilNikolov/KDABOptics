"""Compare fixed metal regions in matching six-eye shots.
The farther ribs are close to pixel pitch. Report fine gradients separately
from broad panel variation rather than treating sharpness as fidelity."""
from night_report import ROOT,read,export
import cv2,numpy as np
cv2.setNumThreads(1)
def patch(img):
    y=img.astype('float32')@np.array([.0722,.7152,.2126],'float32')
    low=cv2.GaussianBlur(y,(0,0),5.)
    high=y-cv2.GaussianBlur(y,(0,0),.83)
    return dict(mean=round(float(y.mean()),2),coarse_sd=round(float(low.std()),2),
        fine_sd=round(float(high.std()),2),p99_edge=round(float(np.percentile(abs(np.diff(y,axis=0)),99)),2))
def scan():
    rows=[]
    for hour in [2050,1450]:
        dirs=[ROOT/f'H_metal{k}_{hour}'/'00_B739_ring' for k in [0,1]]
        if not all((p/'trial.json').is_file() for p in dirs):continue
        meta=[read(p/'trial.json') for p in dirs]
        for i,region,y,x in [(4,'near',slice(763,905),slice(310,695)),(4,'far',slice(666,720),slice(315,677)),(3,'slope',slice(750,850),slice(420,708))]:
            lens=[d['lenses'][f'cam{i}'] for d in meta]
            for k in ['forward','right','enu','f_px','projection','ev']:
                assert np.allclose(lens[0][k],lens[1][k],atol=1e-6,rtol=0)
            for j,p in enumerate(dirs):
                im=cv2.imdecode(np.fromfile(p/f'Camera{i}.png',np.uint8),1)
                assert im.shape[1]==1024
                rows.append(dict(hour=hour/100,eye=i,zone=region,finish=j,**patch(im[y,x])))
    export('roof_regions.csv',rows)
    return rows
if __name__=='__main__':
    for row in scan():print(*row.values())
