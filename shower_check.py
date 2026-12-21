"""Quantify transient precipitation in fixed patches on the 20 degree camera.
Compressed film differences include codec error. Use a dry control in the same
capture format. No aircraft areas or classification."""
import csv,json,subprocess,sys
import numpy as np
from pathlib import Path
R=Path(__file__).resolve().parent/'Results/Overnight'
def patches(p):
    meta=json.loads((p/'film.json').read_text())
    t=json.loads((p/'trial.json').read_text())
    assert meta['size']==[1936,746] and meta['camera_indices']==[0,1]
    assert t['lenses']['cam1']['fov']==20 and t['lenses']['cam1']['height']==720
    # 944 x 531 at (976,96). Omit label, credits and the moving horizon band.
    n=96
    args=['ffmpeg','-nostdin','-loglevel','error','-threads','1','-i',str(p/'Live.mp4'),
          '-filter_threads','1','-vf','crop=840:496:1028:112,format=gray','-frames:v',str(n),
          '-pix_fmt','gray','-f','rawvideo','pipe:1']
    result=subprocess.run(args,check=True,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    frames=np.frombuffer(result.stdout,'u1').reshape(n,496,840)
    stats=t['stats']
    row=dict(tag=p.parent.name,fps=round(stats['delivery_fps'],2),age95=round(stats['p95_age_ms'],2),
        particle_ms=t['weather'].get('particle_exposure_ms','legacy'),
        diffusion=round(t['weather'].get('cloud_diffusion',0),3),
        holds=sum(x==y for x,y in zip(meta['serials'][:n-1],meta['serials'][1:n])))
    for area,box in [('sky',frames[:,4:140,:]),('trees',frames[:,357:480,:])]:
        # Subsample reference in time to bound memory.
        mid=np.median(box[::6],axis=0).astype('int16')
        diff=box.astype('int16')-mid
        row[area+'_p999']=round(float(np.percentile(np.abs(diff),99.9)),2)
        row[area+'_bright_pct']=round(float((diff>8).mean())*100,4)
        row[area+'_dark_pct']=round(float((diff<-8).mean())*100,4)
    return row
def optics():
    # Validate the shader approximation by integrating dense ray samples in
    # units of Gaussian sigma. Report relative area compared with a still disc.
    x=np.linspace(-80,80,16001)
    tests=[]
    for q in np.geomspace(.025,64,128):
        power=np.maximum(0.,abs(x)-max(0.,q-.42))**2
        intensity=np.exp(-.5*power)*2./(2.+1.59576912*max(0.,q-.42))
        tests.append(intensity.sum()*.01/np.sqrt(2*np.pi))
    print('Energy relative to stationary disc',round(min(tests),3),round(max(tests),3))
    assert max(abs(np.array(tests)-1.))<.0001
    return tests
def check():
    films=['C_clear1500','C_rain1800','C_snow1700','C_storm1900','M_standard','M_drops','M_ceiling','M_shower','M_passing','M_squall','M_flakes']
    rows=[]
    for name in films+['M2_rain650','M2_rain1250','M2_rain2000']:
        p=R/name/'00_B739_rotate'
        if (p/'film.json').exists() and (p/'trial.json').exists():
            row=patches(p)
            rows.append(row)
            print(name,row['sky_p999'],row['trees_p999'],row['trees_bright_pct'])
    if rows:
        with (R/'Review'/'particle_response.csv').open('w',newline='') as f:
            c=csv.DictWriter(f,fieldnames=rows[0]);c.writeheader();c.writerows(rows)
if __name__=='__main__':
    optics()
    if '--math' not in sys.argv:check()
