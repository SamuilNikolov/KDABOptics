"""Verify that near-field material changes stay below the fixed aircraft sightlines."""
import cv2,numpy as np
from night_report import ROOT,export,read
cv2.setNumThreads(1)

def image(path,eye):
    img=cv2.imdecode(np.fromfile(path/f'Camera{eye}.png',np.uint8),1)
    assert img.shape[1]==1280 and img.shape[0]>720
    return img[:720]

def compare():
    results=[]
    for hour in (1500,2050):
        for level in [1,2]:
            d=ROOT/f'G3_grain{level}_{hour}'
            ref=ROOT/f'G3_grain0_{hour}'
            if read(d/'state.json',{}).get('stage')!='complete':continue
            for path in sorted(d.glob('0*')):
                baseline=ref/path.name
                a,b=read(baseline/'trial.json'),read(path/'trial.json')
                for i in [0,1]:
                    eye=f'cam{i}'
                    for k in ['enu','forward','right','ev','f_px','height','electrons']:
                        assert np.allclose(a['lenses'][eye][k],b['lenses'][eye][k],atol=1.e-6,rtol=0)
                    assert b['lenses'][eye]['electrons']==0
                    absdiff=cv2.absdiff(image(baseline,i),image(path,i)).max(axis=2)
                    for area,y,z in [('sky and aircraft',0,400),('middle',400,560),('foreground',560,720)]:
                        patch=absdiff[y:z]
                        results.append(dict(tag=d.name,shot=path.name,eye=eye,area=area,
                            tested=patch.size,changed_1plus=int((patch>0).sum()),
                            changed_4plus=int((patch>=4).sum()),changed_12plus=int((patch>=12).sum()),
                            mean_abs_peak=round(float(patch.mean()),4),
                            p99_abs_peak=round(float(np.percentile(patch,99)),2)))
    export('inset_bounds.csv',results)
    for area in ['sky and aircraft','foreground']:
        subset=[r for r in results if r['area']==area]
        print(area,len(subset),'views',sum(r['changed_1plus'] for r in subset),'changed of',
            sum(r['tested'] for r in subset),'pixels, 4 or more codes',sum(r['changed_4plus'] for r in subset))
if __name__=='__main__':compare()
