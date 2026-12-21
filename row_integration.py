"""Validate signed row timing on a fixed camera using existing independent poses.
The fleet uses a 3 ms box exposure and 2 ms total scan. Five one-millisecond
quadrature bins cover all rows. No image motion interpolation or pose inference.
"""
from verify_integration import ROOT,read,export,np,Image,encode,decode
from pathlib import Path
def weights(h,scan,exposure=3):
    # Integrate by differencing the CDF of the rectangular row exposure.
    duration=exposure+abs(scan)
    center=np.linspace(-scan/2,scan/2,h)
    edges=np.linspace(-duration/2,duration/2,6)
    x=(edges[:,None]-center)/exposure+.5
    return np.diff(x.clip(0,1),axis=0)

def test():
    for h in [432,531,576,720,1024]:
        for sign in [-1.,1.]:
            scan=sign*2.
            w=weights(h,scan)
            assert np.allclose(w.sum(0),1.) and w.min()>=0
            assert np.allclose(w,weights(h,-scan)[:,::-1])
            assert np.allclose(w[:,0],np.array([1,1,1,0,0])[::int(sign)]/3.)
            assert np.allclose(np.arange(-2,3)@w,np.linspace(-sign,sign,h))
            for dt in [0.,.77*sign,1.33*sign,scan]:
                scale=dt/(3.+abs(dt))
                pos=(np.arange(h)-.5*(h-1))/(h-1)
                span=1.-abs(scale)
                start=.5+pos*scale-span*.5
                bins=[0,1,3,4,2]
                v=np.stack([np.maximum(0,np.minimum(start+span,(i+1)/5)-np.maximum(start,i/5))/span for i in bins])
                assert np.allclose(v,weights(h,dt)[bins])
    print('Verified forward, reverse and simultaneous exposure at five active sensor heights')

def raster(p,h):
    with Image.open(p) as im:
        assert im.height>h
        return np.asarray(im.crop((0,0,im.width,h)).convert('RGB'))

def run():
    rows=[]
    for shot in ('00_B739_outbound','01_DA42_outbound'):
        base=ROOT/'I2_aa1_0'/shot
        ref=read(base/'trial.json')
        h=ref['lenses']['cam0']['height']
        sizes=read(base/'Instant'/'schedule.json')['frames']
        assert np.allclose([k['offset_s'] for k in sizes if k['n']==5],[-.002,-.001,.001,.002])
        stack=np.stack([raster(base/'Camera0.png' if i==2 else base/'Instant'/f't5_{i}.png',h) for i in range(5)])
        keep=(np.ptp(stack,axis=0).max(2)>=12)&(stack.max(axis=(0,3))<248)
        y=np.nonzero(keep)[0]
        assert len(y)>500
        linear=decode(stack[:,keep])
        def predict(w):
            return encode(np.sum(w[:,y,None]*linear,axis=0))
        global3=predict(weights(h,2)*0+np.array([0,1,1,1,0])[:,None]/3)
        for k,sign in enumerate([2,-2]):
            take=ROOT/f'I4_scan{k}'/shot
            d=read(take/'trial.json')
            if not d:continue
            assert d['fleet_readout_ms']==sign and d['shutter_ms']==3 and d['shutter_samples']==5
            for key in ['forward','enu','fov','height','ev','sigma_center_px','fringe_px']:
                assert np.allclose(ref['lenses']['cam0'][key],d['lenses']['cam0'][key],rtol=0,atol=1e-5)
            correct,opposite=[predict(weights(h,s)) for s in (sign,-sign)]
            for file in sorted((take/'Repeated').glob('check*.png'))+[take/'Camera0.png']:
                obs=raster(file,h)[keep]
                err=lambda x:round(float(abs(obs-x).mean()),4)
                good,rev,simul=map(err,[correct,opposite,global3])
                rows.append(dict(actor=d['actor'],frame=file.stem,readout_ms=sign,pixels=len(y),
                    row_span_px=int(np.ptp(y)),forward_mae=good,opposite_mae=rev,simultaneous_mae=simul,
                    best_direction=good<min(simul,rev),fps=round(d['stats']['delivery_fps'],2)))
            print(shot,sign,rows[-1])
    if rows:
        export('row_integration.csv',rows)
        print(sum(r['best_direction'] for r in rows),'of',len(rows),'agree with programmed timing')
if __name__=='__main__':test();run()
