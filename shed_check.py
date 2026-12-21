"""Display-luminance samples on the same registered DA42 crops across sun angles.
The closest doors in Camera1 are a control on a separate mesh.
"""
from night_report import ROOT,read,export
from wet_registration import load
import cv2,numpy as np
cv2.setNumThreads(1)
def run():
    rows=[]
    for prefix,stamp in [(k,t) for k in ('Z_bay','Z2_park') for t in (2050,1450)]:
        for cam,name,x,y,w,h in [
                (0,'bay',369,528,438,59),(0,'roof',570,498,235,16),
                (0,'edge',1115,384,150,68),(0,'front_roof',119,614,456,17),
                (1,'front_doors',210,475,830,40),(1,'front_roof',340,431,105,5),
                (1,'panel',541,482,127,32),(1,'storage_roof',388,586,210,11),
                (1,'foreground',243,566,608,118)]:
            a=ROOT/f'{prefix}0_{stamp}/00_DA42_rotate'
            b=ROOT/f'{prefix}1_{stamp}/00_DA42_rotate'
            if not (b/'trial.json').is_file():continue
            for p in [a,b]:
                rec=read(p/'trial.json')
                u=rec['lenses'][f'cam{cam}']
                assert u['fov']==(6 if cam==0 else 20) and u['height']==720
                if p==a:ref=u
                else:assert np.allclose(u['forward'],ref['forward']) and np.allclose(u['enu'],ref['enu'])
                pix=load(p,cam,720)
                fine=pix-cv2.GaussianBlur(pix,(11,11),1.8)
                region=pix[y:y+h,x:x+w]
                if p==a:before=region.copy()
                rows.append(dict(tag=p.parent.name,camera=cam,area=name,mean=round(float(region.mean()),2),
                    sd=round(float(region.std()),2),detail_sd=round(float(fine[y:y+h,x:x+w].std()),3),
                    mean_abs_change=round(float(abs(region-before).mean()),2),percent_gt4=round(float((abs(region-before)>4).mean())*100,1)))
                if p==b:print(*rows[-1].values())
    export('shed_regions.csv',rows)
if __name__=='__main__':run()
