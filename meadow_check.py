"""Sensitivity of the grain in the near field to modeled clumps.
Project centers of geometry independently of image brightness. Exclude
the horizon and top of the frame. Some samples may be behind buildings
or trees, so also report how much of that region actually changed."""
from night_report import ROOT,read,export
from surface_probe import parts,base
from optics import np,lens_from_record
import cv2
cv2.setNumThreads(1)
def grass():
    blocks=[]
    for i in (0,1):
        _,xyz,*rest=next(parts(base/f'MeadowLab/turf{i}.glb'))
        blocks.append(xyz.reshape(-1,4,3).mean(1))
    return np.concatenate(blocks)
def samples(lens,pts):
    front=lens.R[0]
    rel=pts-lens.eye
    forward=(rel*front).sum(1)
    side=np.abs((rel*lens.R[1]).sum(1))
    pitch=(rel*lens.R[2]).sum(1)
    use=(side<forward*.52*lens.w/lens.f)&(pitch<0)
    xy,keep=lens.project(pts[use])
    x,y=np.rint(xy[keep]).astype(int).T
    m=np.zeros((lens.h,lens.w),np.uint8)
    m[y,x]=1
    # Avoid the optical border and use only groundward sample clusters.
    m=cv2.boxFilter(m,cv2.CV_16U,(11,11),normalize=False)>=3
    m[:int(lens.h*.55)]=False
    m[-8:]=False
    m[:,:8]=False
    m[:,-8:]=False
    return m,len(x)
def scan(name='G_turf',first=0,last=1):
    pts=grass()
    rows=[]
    for hour in (1550,2050):
        for control in sorted((ROOT/f'{name}{first}_{hour}').glob('*/trial.json')):
            other=ROOT/f'{name}{last}_{hour}'/control.parent.name
            if not (other/'trial.json').exists():continue
            pair=[read(control),read(other/'trial.json')]
            for i in (0,1):
                cam=[lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),i,True) for t in pair]
                assert np.allclose(cam[0].R,cam[1].R,rtol=0,atol=1.e-6)
                mask,count=samples(cam[0],pts)
                if mask.sum()<400:continue
                def patch(p):
                    img=cv2.imdecode(np.fromfile(p/f'Camera{i}.png','u1'),1)[:cam[0].h]
                    return img.astype('float32')@np.array([.0722,.7152,.2126],'float32')
                a,b=patch(control.parent),patch(other)
                delta=b[mask]-a[mask]
                def detail(x):
                    return round(float(np.mean(abs(x-cv2.GaussianBlur(x,(0,0),1.25))[mask])),3)
                row=dict(hour=hour/100,case=control.parent.name,cam=i,centers=count,roi_pixels=int(mask.sum()),
                     luma_before=round(float(a[mask].mean()),2),luma_after=round(float(b[mask].mean()),2),
                     detail_before=detail(a),detail_after=detail(b),mae=round(float(abs(delta).mean()),3),
                     changed_pct=round(100*float((abs(delta)>3).mean()),2))
                rows.append(row)
    export('meadow.csv' if name=='G_turf' else f'cut_{first}_{last}.csv',rows)
    return rows
if __name__=='__main__':
    for row in scan():print(*row.values())
    if (ROOT/'O_mow0_1550').exists():
        for a,b in [(0,1),(0,2),(1,2)]:scan('O_mow',a,b)
