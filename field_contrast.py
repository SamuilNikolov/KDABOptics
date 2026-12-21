"""Local airframe contrast in matched scenes at simulated geometric locations.

This evaluates rendered tone separation, not recognition, atmospheric visibility
in metres or a fitted match to a real sensor. Uses only authored geometry and
known transforms, leaving every credited source unchanged.
"""
from solar_check import (ROOT,read,np,cv2,Fleet,axes,lens_of,clock,mesh,raster,load,export)

def stencil(fleet,path,t,eye):
    actor=t['actor']
    pose=fleet.at(clock(path,fleet,actor))[actor]
    lens=lens_of(t,eye)
    v,tri=mesh(actor)
    mask=raster(lens,pose[:3]+v@axes(*pose[3:]),tri)
    body=(mask>=.7)
    assert body.sum()>24
    # Compare a rendered pixel to the local field immediately outside the
    # projected silhouette. Keep a two-pixel guard for PSF and AA bleed.
    guard=cv2.dilate((mask>.05).astype('uint8'),np.ones((5,5),'u1'))
    outside=(1.-guard).astype('f')
    radius=11. if eye==0 else 5.
    def blur(a):return cv2.GaussianBlur(a,(0,0),radius)
    freq=blur(outside)
    zone=body&(freq>.10)
    assert zone.sum()>=24
    return lens,zone,outside,blur,freq,np.linalg.norm(pose[:3]-lens.eye)

def measure(fleet,runs):
    references={}
    rows=[]
    for run in runs:
        if read(run/'state.json',{}).get('stage')!='complete':continue
        for p in sorted(run.glob('*_*_*')):
            if p.name.split('_')[1] not in ('B739','A320neo') or not p.name.endswith(('_rotate','_land')):continue
            t=read(p/'trial.json')
            w=t['weather']
            for i in (0,1):
                key=t['actor'],i
                if key not in references:references[key]=stencil(fleet,p,t,i)
                lens,zone,outer,blur,freq,distance=references[key]
                m=lens_of(t,i)
                assert lens.f==m.f and np.allclose(lens.eye,m.eye) and np.allclose(lens.R,m.R,atol=1e-6)
                luma=load(p,i,lens.h).astype('f')
                background=blur(outer*luma)[zone]/freq[zone]
                observed=luma[zone]
                diff=observed-background
                rows.append(dict(run=run.name,actor=key[0],eye=i,range_m=round(float(distance),2),px=len(diff),
                    ev=round(t['lenses'][f'cam{i}']['ev'],3),fog=round(w['fog_density'],5),
                    fill=round(w['sky_factor'],3),nearby_luma=round(float(np.median(background)),2),
                    dark_p05=round(float(np.percentile(diff,5)),2),bright_p95=round(float(np.percentile(diff,95)),2),
                    separation_rms=round(float(np.sqrt(np.mean(diff*diff))),2),
                    clipped_pct=round(100*(observed>=253).mean(),2),
                    fps=round(t['stats']['delivery_fps'],2)))
                print(*rows[-1].values())
    return rows
if __name__=='__main__':
    runs=[*sorted(ROOT.glob('X5_level*_foliage')),*sorted(ROOT.glob('X7_deck*'))]
    rows=measure(Fleet(),runs)
    if rows:export('field_contrast.csv',rows)
