"""Paired, offline Unreal checks of visible aircraft influence at retained instants.

Replay a still. Move only the designated virtual aircraft below the scene.
Return to the original pose. Keep the check independent of proposal generation.
No report, RF, external input or network destination other than loopback.
"""
from mount_run import design,validate,SimpleNamespace,launch_capture,ROOT,out as original
from range_run import bridge,save_json,read_json,zlib,np
from fisheye_layout import configure
from sitegeo import llh
from study_images import image
from time import perf_counter
import sys,hashlib

out=ROOT/'Results/TargetEffect'
def collect(sub,model,folder,noise):
    # No object detector in this pass. Only use the frozen deltas after exit.
    first=sub.read(60).meta
    assert first['accepted']==first['rejected']==0 and first['settled']
    config=design(folder.name)
    hub=bridge.hub
    configure(hub,None,config['pitch'],0,t=0,radius=config['radius'])
    for i,profile in enumerate(config['specs']):hub.push('calibration',f'cam{i}',profile)
    for i in range(6):hub.push('response',f'cam{i}',dict(zip(bridge.response_keys,[1,*config['response']])))
    prior=original/folder.name
    baseline=read_json(prior/'00.json')['calibration']
    validate(baseline,config)
    anchor=llh(np.array([0.,0.,-1000.]))
    rows=[];ages=[]
    def get(count,stamp,when):
        until=perf_counter()+15
        while perf_counter()<until:
            f=sub.read(6)
            meta=f.meta
            assert 'aircraft' not in meta and 'poses' not in meta and meta['rejected']==0
            if meta['accepted']<count:continue
            assert meta['settled'] and meta['loaded_percent']==100 and meta['accepted']==count
            assert meta['seek_stamp']==stamp and meta['rate']==0 and abs(meta['time_s']-when)<1e-6
            assert baseline=={k:meta[k] for k in baseline}
            ages.append((perf_counter()-f.captured)*1000)
            return f
        raise TimeoutError('capture not synchronized')
    for j in range(30):
        trial=read_json(prior/f'{j:02d}.json')
        subject=trial['plan']['subject']
        row=trial['rows'][19]
        when=row['t']
        stamp=2*j+1
        command=dict(t=stamp,seconds=when,rate=0)
        hub.push('replay','fleet',command)
        n=18+3*j+1
        initial=get(n,stamp,when)
        hub.push('truth',subject,dict(t=j+1,lon=float(anchor[0]),lat=float(anchor[1]),
                 h=float(anchor[2]),heading=0,pitch=0,roll=0))
        hidden=get(n+1,stamp,when)
        hub.push('replay','fleet',dict(command,t=stamp+1))
        final=get(n+2,stamp+1,when)
        data=dict(j=j,subject=subject,phase=trial['plan']['phase'],t=when,frozen=row['crc'])
        for name,f in [('initial',initial),('hidden',hidden),('final',final)]:
            data[name]=dict(crc=zlib.crc32(f.bgr),frame=f.meta['frame'],serial=f.serial)
        # Retain a sparse reconstruction of both interventions relative to the archived RGB.
        stored=image(prior/f'{j:02d}.png')[0]
        assert zlib.crc32(stored)==row['crc']
        delta={}
        for name,f in [('initial',initial),('hidden',hidden),('final',final)]:
            if data[name]['crc']==row['crc']:
                assert np.array_equal(stored,f.bgr)
                data[name]['different']=0
                continue
            where=np.flatnonzero(stored.ravel()!=f.bgr.ravel())
            if len(where)>250000:raise ValueError(('gross mismatch',j,name,len(where)))
            data[name]['different']=len(where)
            delta[name+'_indices']=where.astype('u4')
            delta[name+'_values']=f.bgr.ravel()[where]
        np.savez_compressed(folder/f'{j:02d}.npz',**delta)
        rows.append(data)
        print(j,subject,[data[q]['different'] for q in ('initial','hidden','final')],flush=True)
    return dict(records=rows,latency_ms=np.percentile(ages,[50,95]).tolist(),stats=sub.stats())
def run(name):
    if name not in ('site','base','broad','cached','cached_clear','larger','planar'):
        raise ValueError('choose an accelerated or common-center optical trial')
    d=design(name)
    path=out/name
    path.mkdir(parents=True,exist_ok=True)
    if (path/'run.json').exists():raise ValueError('capture exists')
    source=original/name/'run.json'
    sha={k:hashlib.sha256(file.read_bytes()).hexdigest() for k,file in {
         'reference':source,'target_effect.py':ROOT/'target_effect.py','rig.json':ROOT/'Data/rig.json',
         'circuits.json':ROOT/'Data/circuits.json','OpticsDisplay.cpp':ROOT/'Sim/Source/KDABOptics/OpticsDisplay.cpp'}.items()}
    args=SimpleNamespace(label='effect',edge=1024,electrons=0,step_hz=12,**d)
    launch_capture(path,args,sha,collect,67 if name=='larger' else 53)
if __name__=='__main__':run(sys.argv[1])
