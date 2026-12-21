"""Measure high-frequency signal in the same fixed sky area at native size.
The upper sky is a radiometric control region. It is not a uniform flat field.
No segmentation, no rescaling and no file edits.
"""
from night_report import ROOT,read,export
from film_detail import first_image
import numpy as np,cv2
cv2.setNumThreads(1)

def read_eye(path):
    d=read(path/'trial.json')
    cam=d['lenses']['cam0']
    film=read(path/'film.json')
    assert d['edge']==cam['height']==1024 and film['camera_indices']==[0]
    assert cam['projection']==2 and cam['fit']==1 and cam['fov']==190
    first=np.genfromtxt(path/'timestamps.csv',names=True,delimiter=',',max_rows=1)
    assert first['serial']==film['serials'][0]
    source=cv2.imdecode(np.fromfile(path/'Start.png','u1'),1)[:1024].astype('f')
    raw=cv2.transform(source,np.array([[.0722,.7152,.2126]],'f'))
    movie=first_image(path/'Live.mp4',film['size'])[:1024]
    # Same off-sun portion of the upper sky, away from aperture edges and clouds.
    area=np.s_[155:287,335:505]
    return d,raw[area],movie[area]

def hh(a):
    return .5*(a[::2,::2]-a[1::2,::2]-a[::2,1::2]+a[1::2,1::2])

def assess(a,b):
    rows=[]
    captures=[read_eye(p/'00_B739_ring') for p in (a,b)]
    d,e=[k[0] for k in captures]
    for k in ['cx','cy','f_px','forward','up','enu','ev','sigma_center_px','sigma_rim_px','falloff_ev','fringe_px']:
        assert np.allclose(d['lenses']['cam0'][k],e['lenses']['cam0'][k],rtol=0,atol=1e-6)
    for p,(trial,raw,movie) in zip((a,b),captures):
        c=trial['lenses']['cam0']
        for kind,img in [('native',raw),('mp4',movie)]:
            rows.append(dict(run=p.name,source=kind,electrons=c['electrons'],read_e=round(c['read_e'],2),
                mean_luma=round(float(img.mean()),4),haar_sd=round(float(hh(img).std()),4),
                rms_to_native=round(float(np.sqrt(np.mean((img-raw)**2))),4)))
    return rows

def run():
    rows=[]
    for x,y in [('N3_eye1024_0','N3_eye1024_3'),('N4_rgb_ring0','N4_rgb_ring24000')]:
        if all(read(ROOT/k/'state.json',{}).get('stage')=='complete' for k in (x,y)):
            rows.extend(assess(ROOT/x,ROOT/y))
    if rows:export('noise_transfer.csv',rows)
    for r in rows:print(*r.values())
    return rows
if __name__=='__main__':run()
