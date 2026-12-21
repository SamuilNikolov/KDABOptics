"""Directional luminance audit using the realized lens and full-size credited sensor image."""
from night_report import ROOT,read,export
from optics import lens_from_record
import numpy as np
from PIL import Image

def measure(path):
    trial=read(path/'trial.json')
    rows=[]
    for name,c in trial['lenses'].items():
        i=int(name[3:])
        camera=lens_from_record(dict(cameras=trial['lenses'],edge=trial['edge']),i,cropped=True)
        with Image.open(path/f'Camera{i}.png') as source:
            assert source.width==camera.w and source.height>=camera.h
            # Exclude the attribution strip from statistics. Files stay intact.
            rgb=np.array(source.crop((0,0,camera.w,camera.h)).convert('RGB'))[2::4,2::4].astype(np.float32)
        y,x=np.mgrid[2:camera.h:4,2:camera.w:4]
        uv=np.stack((x,y),axis=2)
        ray,valid=camera.rays(uv)
        valid&=np.linalg.norm(uv-camera.center,axis=2)<camera.radius-3
        elev=np.rad2deg(np.arcsin(np.clip(ray[:,:,2],-1,1)))
        for label,lo,hi in [('down',-91,-8),('field',-8,-1),('horizon',-1,1),('up',1,91)]:
            values=rgb[valid&(elev>=lo)&(elev<hi)]
            if len(values)<64:continue
            # Encoded Rec.709 luma in display code values, not radiance.
            luma=(values*[.2126,.7152,.0722]).sum(axis=1)
            p1,p10,p50,p90,p99=np.round(np.percentile(luma,[1,10,50,90,99]),2)
            rows.append(dict(run=path.parent.name,take=path.name,eye=name,region=label,n=len(values),
                shoulder=trial.get('shoulder',0.),
                sky_factor=round(trial['weather']['sky_factor'],3),fog=round(trial['weather']['fog_density'],5),
                ev=round(c['ev'],3),falloff=round(c['falloff_ev'],3),p1=p1,p10=p10,p50=p50,p90=p90,p99=p99,
                near_black_pct=round(100*np.mean(luma<12),3),bright_channel_pct=round(100*np.mean(values.max(axis=1)>=253),3)))
    return rows

def audit():
    rows=[]
    for prefix in ['R_fps768_768_1','R_fps768_1024_2','P_ring2','E_fill*','E[23]_toe*','X_sky*','X2_dusk*','X3_cover*','X5_level*']:
        for d in sorted(ROOT.glob(prefix)):
            if read(d/'state.json',{}).get('stage')!='complete':continue
            for take in sorted(d.glob('*/trial.json')):
                if prefix.startswith('R_') and not take.parent.name.startswith('00'):continue
                rows.extend(measure(take.parent))
    export('exposure.csv',rows)
    return rows
if __name__=='__main__':
    for r in audit():
        if r['eye']=='cam0':print(r['run'],r['region'],r['p10'],r['p50'],r['near_black_pct'],r['bright_channel_pct'])
