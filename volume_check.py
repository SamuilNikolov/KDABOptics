"""Measure apparent changes in the projected high sky, native and H.264.
Band contrast describes texture. It does not estimate cloud coverage.
"""
from skyflow_check import ROOT,read,export,calibration,sky_rays,film_endpoints,response,cv2,np

def metrics(folder):
    d=read(folder/'trial.json')
    lens,sun=calibration(d)
    assert d['actor']=='B739' and lens.w==1280
    w=d['weather']['clouds']
    if folder.parent.name.startswith(('X6','X8')):
        assert int(folder.parent.name[-1])==w['study']
    log=np.genfromtxt(folder/'timestamps.csv',names=True,delimiter=',')
    table=np.genfromtxt(folder/'cloud_shift.csv',delimiter=',',skip_header=1)
    assert np.allclose(log['capture'],table[:,0],rtol=0,atol=1e-6)
    native=[cv2.imdecode(np.fromfile(folder/(s+'Context.png'),np.uint8),0)[:lens.h] for s in ('Start','End')]
    frames,serial=film_endpoints(folder)
    idx=np.searchsorted(log['serial'],serial)
    assert np.array_equal(log['serial'][idx],serial)
    for name,images,ids in [('native',native,[0,-1]),('film',frames,idx)]:
        wind=table[ids[1],1:]-table[ids[0],1:]
        pix,rays=sky_rays(lens,images[0].shape[1],sun)
        y,x=pix.T[::-1]
        b=images[0].astype('f')
        scale=b.shape[1]/lens.w
        def band(s):return cv2.GaussianBlur(b,(0,0),scale*s)[y,x]
        f,g,h=map(band,[2,7,26])
        std=lambda x:round(float(x.std()),4)
        yield dict(run=folder.parent.name,format=name,study=w.get('study',0),
            noise_factor=w.get('noise_factor',1),layout_factor=w.get('layout_factor',1),
            luma=round(float(b[y,x].mean()),2),fine_sd=std(f-g),mid_sd=std(g-h),
            clipped_pct=round(100*(b[y,x]>=253).mean(),3),fps=round(d['stats']['delivery_fps'],2),
            age95_ms=round(d['stats']['p95_age_ms'],2),**response(images,lens,sun,wind))

if __name__=='__main__':
    rows=[]
    for p in [ROOT/'X4_direct1',*sorted(ROOT.glob('X6_volume*')),*sorted(ROOT.glob('X8_volume*'))]:
        if read(p/'state.json',{}).get('stage')!='complete':continue
        for row in metrics(p/'00_B739_outbound'):
            print(*row.values())
            rows.append(row)
    if len(rows)>2:export('volume_check.csv',rows)
