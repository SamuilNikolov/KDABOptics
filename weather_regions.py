"""Fixed angular patches in the 6-degree 737 rotation validation stills.
Report display codes weighted by Rec.709 luminance coefficients. These are
relative rendered contrasts, not scene luminance or meteorological visibility."""
import csv,json
from pathlib import Path
import cv2,numpy as np
cv2.setNumThreads(1)
R=Path(__file__).resolve().parent/'Results/Overnight'
def run():
    rows=[]
    reference=None
    for path in sorted([*R.glob('[CME]_*/00_B739_rotate/trial.json'),*R.glob('[ME]2_*/00_B739_rotate/trial.json')]):
        p=path.parent
        t=json.loads(path.read_text())
        a=json.loads((p.parent/'request.json').read_text())['arguments']
        cam=t['lenses']['cam0']
        if t['edge']!=1280 or cam['fov']!=6 or cam['height']!=720:continue
        pose=np.array([cam[k] for k in ['enu','forward','right','up']])
        if reference is None:reference=pose
        assert np.allclose(pose,reference,rtol=0,atol=1e-6)
        img=cv2.imdecode(np.fromfile(p/'Camera0.png',np.uint8),1)[:720]
        y=img.astype('float32')@np.array([.0722,.7152,.2126],'float32')
        w=t['weather']
        row=dict(tag=p.parent.name,preset=a[a.index('--preset')+1] if '--preset' in a else 'scattered',utc_hour=float(a[a.index('--hour')+1]),
            shoulder=t.get('shoulder',0.),sky_factor=round(w['sky_factor'],3),falloff=round(cam['falloff_ev'],3),
            fps=round(t['stats']['delivery_fps'],2),age95_ms=round(t['stats']['p95_age_ms'],2),
            fog=w['fog_density'],ev=round(cam['ev'],3),sun_lux=round(w['sun_lux'],2),
            particle_ms=w.get('particle_exposure_ms',0),cloud_diffusion=round(w.get('cloud_diffusion',0),4),
            sky_blue_minus_red=round(float(np.mean(img[90:180,520:760,0].astype(float)-img[90:180,520:760,2])),2),
            shadow_pct=round(100*float((y<=4).mean()),4),highlights_pct=round(100*float((y>=251).mean()),4))
        for key,zone in dict(sky=y[90:180,520:760],horizon=y[232:320,525:755],
                runway=y[380:445,755:930],center=y[318:396,493:785],canopy=y[565:677,64:232]).items():
            row[key+'_median']=round(float(np.median(zone)),2)
            row[key+'_range98']=round(float(np.ptp(np.percentile(zone,[1,99]))),2)
        rows.append(row)
    if rows:
        with (R/'Review'/'weather_regions.csv').open('w',newline='') as f:
            c=csv.DictWriter(f,fieldnames=rows[0]);c.writeheader();c.writerows(rows)
        for row in rows:print(row['tag'],row['horizon_range98'],row['center_range98'],row['canopy_range98'],row['fps'])
if __name__=='__main__':run()
