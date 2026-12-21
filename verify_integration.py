"""In-engine shutter experiment checked against independent paused samples.
The numerical reference de-encodes quantized snapshots. No reference frame
is substituted into any engine capture. Bright clipped samples are excluded.
"""
from night_report import read,ROOT,export
import numpy as np
from pathlib import Path
from PIL import Image
from sitegeo import save_json

modes=[(3,2),(5,5)]
def offsets(n,ms):
    return (np.arange(n)-n//2)*ms*.001/n

def repeat_paused(a,sub,t,target):
    """Save repeat measurements before timing, with unmodified frame credits."""
    from rooftop_trials import get_eye
    from runway_views import snap,credited
    folder=target/'Repeated'
    folder.mkdir(exist_ok=False)
    records=[]
    for j in range(12):
        f=sub.read(90)
        assert abs(f.meta['time_s']-t)<1.e-6 and f.meta['rate']==0
        assert f.meta['shutter_samples']==a.temporal
        name='check%02d.png'%j
        snap(folder/name,credited(get_eye(f,0),f.meta))
        records.append(dict(file=name,serial=f.serial,ue_frame=f.meta['frame'],scene_s=f.meta['time_s']))
    save_json(folder/'records.json',records)
    f=sub.read(90)
    assert f.serial>records[-1]['serial'] and abs(f.meta['time_s']-t)<1.e-6
    return f

def reference(a,sub,t,stamp,folder):
    from overnight import replay,wait_ready,status
    from runway_views import snap,credited
    from rooftop_trials import get_eye
    baseline=folder/'Instant'
    baseline.mkdir(exist_ok=False)
    records=[]
    for n,ms in modes:
        for index,dx in enumerate(offsets(n,ms)):
            if dx==0:continue
            moment=float(t+dx)
            status(a,'shutter reference',offset_ms=round(dx*1000,5))
            replay(moment,0)
            frame=wait_ready(a,sub,moment,stamp)
            assert frame.meta['rate']==0 and abs(frame.meta['time_s']-moment)<1.e-6
            name=f't{n}_{index}.png'
            snap(baseline/name,credited(get_eye(frame,0),frame.meta))
            records.append(dict(file=name,n=n,index=index,time=moment,offset_s=float(dx)))
    replay(t,0)
    frame=wait_ready(a,sub,t,stamp)
    assert abs(frame.meta['time_s']-t)<1.e-6
    save_json(baseline/'schedule.json',dict(center=t,frames=records))
    return frame

def encode(x):
    y=np.clip(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14),0,1)
    return 255*np.where(y<.0031308,12.92*y,1.055*y**(1/2.4)-.055)

def decode(rgb):
    v=rgb/255.
    y=np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
    a=2.51-2.43*y
    b=.03-.59*y
    return (np.sqrt(b*b+.56*a*y)-b)/(2*a)

def score(frames,observed):
    v=np.stack(frames)
    mid=v[len(frames)//2].astype('f')
    # Keep only pixels that actually changed over the integration period.
    good=(np.ptp(v,axis=0).max(2)>=12)&(v.max(axis=(0,3))<252)
    if good.sum()<12:raise ValueError('no measurable radiance changes')
    mean=encode(decode(v[:,good]).mean(0))
    error=abs(mean-observed[good])
    frozen=abs(mid[good]-observed[good])
    return dict(changing_pixels=int(good.sum()),integrated_mae=round(float(error.mean()),4),
                integrated_p95=round(float(np.percentile(error,95)),4),
                instantaneous_mae=round(float(frozen.mean()),4),
                preference='integrated' if error.mean()<frozen.mean() else 'inconclusive')

def weight_check(values,observed):
    """Estimate the contribution of each independent instant to a paused result."""
    stack=np.stack(values)
    keep=(np.ptp(stack,axis=0).max(2)>=12)&(stack.max(axis=(0,3))<247)&(observed.max(axis=2)<247)
    n=len(values)
    x=decode(stack[:,keep]).reshape(n,-1).T
    y=observed[keep].ravel()
    w,_,rank,_=np.linalg.lstsq(x,decode(y),rcond=None)
    assert rank==n
    return dict(weights=' '.join(f'{q:.4f}' for q in w),max_weight_error=round(float(np.max(abs(w-1/n))),4),
                fitted_mae=round(float(np.mean(abs(encode(np.maximum(0.,x@w))-y))),3))

def run(prefix='I_sample'):
    results=[]
    fits=[]
    for name in ('00_B739_outbound','01_DA42_outbound'):
        base='I2_aa' if prefix.startswith('I3_boundary') else prefix
        source=ROOT/(base+'1_0')/name
        info=read(source/'trial.json')
        if not info:continue
        height=info['lenses']['cam0']['height']
        def load(p):
            with Image.open(p) as img:
                assert img.width==info['edge'] and img.height>height
                return np.asarray(img.crop((0,0,img.width,height)).convert('RGB'))
        for n,ms in modes:
            target=ROOT/f'{prefix}{n}_{ms}'/name
            check=read(target/'trial.json')
            if not check:continue
            assert check['shutter_ms']==ms and check['shutter_samples']==n
            for key in ['enu','forward','right','fov','projection','ev','f_px','electrons','height']:
                assert np.allclose(info['lenses']['cam0'][key],check['lenses']['cam0'][key],atol=1.e-5,rtol=0)
            data=[load(source/'Camera0.png' if i==n//2 else source/'Instant'/f't{n}_{i}.png') for i in range(n)]
            observed=load(target/'Camera0.png')
            result=score(data,observed)
            for p in [target/'Camera0.png']+sorted((target/'Repeated').glob('check*.png')):
                metrics=weight_check(data,load(p))
                fits.append(dict(trial=target.parent.name,case=name,frame=p.stem,samples=n,**metrics))
            results.append(dict(case=name,samples=n,ms=ms,fps=round(check['stats']['delivery_fps'],2),**result))
    export(prefix+'_weights.csv',fits)
    target_name={'I_sample':'shutter_check.csv','I2_aa':'shutter_aa.csv'}.get(prefix,prefix+'shutter.csv')
    if results:export(target_name,results)
    return results

def self_test():
    codes=np.arange(256)
    assert np.max(abs(encode(decode(codes))-codes))<.0001
    rng=np.random.default_rng(865)
    for n,ms in modes:
        dt=offsets(n,ms)
        assert dt.mean()==0 or abs(dt.mean())<1e-12
        bins=[0 if j==n-1 else (j-n//2 if j<n//2 else j-n//2+1) for j in range(n)]
        assert bins[-1]==0 and sorted(bins)==list(range(-int(n/2),int(n/2)+1))
        raw=rng.integers(5,245,size=(n,128,128,3),dtype=np.uint8)
        for step,index in enumerate(bins):
            radiance=decode(raw[index+n//2])
            acc=(acc*step+radiance)/(step+1) if step else radiance
        output=score(raw,np.round(encode(acc)).astype('uint8'))
        assert output['integrated_p95']<=.5 and output['preference']=='integrated'
        assert score(raw,raw[n//2])['preference']=='inconclusive'
        print(n,ms,bins,output)
if __name__=='__main__':
    self_test()
    for row in run()+run('I2_aa'):print(row)
    for i in (1,2):
        prefix=f'I3_boundary{i}_'
        if any(ROOT.glob(prefix+'*')):
            for row in run(prefix):print(row)
