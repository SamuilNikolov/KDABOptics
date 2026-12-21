"""Exercise actual primed H.264 film path with procedural calibration wedges, no UE session."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from atlas_check import check
from rooftop_trials import Film
from night_report import ROOT,read
import numpy as np

def test_atlas(tmp,h):
    e=768
    t=read(ROOT/'E4_wing2/00_B739_ring/trial.json')
    m=dict(edge=e,cameras=t['lenses'])
    a=SimpleNamespace(tag='calibration',program='rigfilm',tilt=12,edge=e,
                      atlas_film=True,parallel_film=True,prime=True)
    for c in m['cameras'].values():
        c.update(height=h)
    src=np.zeros((2*e,3*e,3),np.uint8)
    for i in range(6):
        y,x=divmod(i,3)
        top=y*e+(e-h)//2
        dest=src[top:top+h,x*e:(x+1)*e]
        dest[:,:,0]=np.arange(e)[None,:]//4
        dest[:,:,1]=np.arange(h)[:,None]//4
        dest[:,:,2]=i*40
    f=SimpleNamespace(bgr=src,meta=m,serial=0,captured=0.)
    p=tmp/'fake'
    p.mkdir(exist_ok=True)
    (tmp/'bench.json').write_text('{"fake":{"delivery_fps":30}}')
    film=Film(a,p,f,list(range(6)),'B739')
    for j in range(5):
        f.captured=j/30
        f.serial=810+j
        film(f)
    film.close()
    rows=list(check(p))
    assert len(rows)==6 and min(r[5] for r in rows)>36 and film.used==list(range(810,814))
    print('Calibration',h,len(rows),min(r[5] for r in rows),film.used)

if __name__=='__main__':
    with TemporaryDirectory() as d:
        for h in [768,432,576]:test_atlas(Path(d),h)
