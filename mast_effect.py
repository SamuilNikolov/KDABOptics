"""Verify the optical footprint of the target in the six live-style sensor layouts."""
from mast_capture import (np,read_json,save_json,ROOT,bridge,inputs,validate,hashlib,sys,shutil,
                         launch_capture,SimpleNamespace,plan as baseline,zlib,time)
from effect_score import reference_folder,out
from sitegeo import llh
from study_images import image

def configuration(key):
    src=reference_folder(key)
    d=read_json(src/'plan.json')
    if key=='physical_135':
        from mast_layout import layout
        d=baseline('raised')
        d.update(layout=layout(135,1.5,1),height_m=1.5)
    if d['fog_density']!=.007:raise ValueError('only the reference weather')
    return d

def measure(sub,model,folder,noise):
    key=folder.name
    src=reference_folder(key)
    q=configuration(key)
    cal=read_json(src/'00.json')['calibration']
    validate(cal,q)
    initial=sub.read(55).meta
    assert initial['settled'] and initial['accepted']==initial['rejected']==0
    hub=bridge.hub
    hub.push('layout','rig',q['layout'])
    for i in range(6):hub.push('response',f'cam{i}',dict(zip(bridge.response_keys,[1,*q['response']])))
    anchor=llh(np.array([0.,0.,-1000.]))
    records=[];ages=[]
    def receive(total,stamp,t):
        until=time.monotonic()+14
        while time.monotonic()<until:
            sample=sub.read(6)
            m=sample.meta
            assert m['rejected']==0 and 'aircraft' not in m and 'poses' not in m
            if m['accepted']<total:continue
            assert m['accepted']==total and m['settled'] and m['loaded_percent']>=99.99
            assert m['rate']==0 and m['seek_stamp']==stamp and abs(m['time_s']-t)<1e-6
            assert cal=={k:m[k] for k in cal}
            ages.append((time.perf_counter()-sample.captured)*1000)
            return sample
        raise TimeoutError('missing intervention')
    for j,info in enumerate(q['windows']):
        clip=read_json(src/f'{j:02d}.json')
        assert info==clip['plan'] and cal==clip['calibration']
        row=clip['rows'][19]
        t=row['t']
        name=info['subject']
        old=image(src/f'{j:02d}.png')[0]
        assert zlib.crc32(old)==row['crc']
        seq=1+2*j
        number=8+3*j
        control=dict(t=seq,seconds=t,rate=0)
        hub.push('replay','fleet',control)
        seen=receive(number,seq,t)
        hub.push('truth',name,dict(t=j+1,lon=float(anchor[0]),lat=float(anchor[1]),h=float(anchor[2]),
             heading=0,pitch=0,roll=0))
        removed=receive(number+1,seq,t)
        hub.push('replay','fleet',dict(control,t=seq+1))
        restored=receive(number+2,seq+1,t)
        rec=dict(j=j,subject=name,phase=info['phase'],t=t,frozen=row['crc'])
        sparse={}
        for label,sample in [('initial',seen),('hidden',removed),('final',restored)]:
            where=np.flatnonzero(old.ravel()!=sample.bgr.ravel())
            if len(where)>400000:raise ValueError((j,label,'background changed',len(where)))
            rec[label]=dict(crc=zlib.crc32(sample.bgr),serial=sample.serial,frame=sample.meta['frame'],different=len(where))
            if len(where):
                sparse[label+'_indices']=where.astype('u4')
                sparse[label+'_values']=sample.bgr.ravel()[where]
        np.savez_compressed(folder/f'{j:02d}.npz',**sparse)
        print(j,name,[rec[x]['different'] for x in ('initial','hidden','final')],flush=True)
        records.append(rec)
    return dict(records=records,latency_ms=np.percentile(ages,[50,95]).tolist(),stats=sub.stats())

def run(key):
    if key not in ['physical_135','mast_pair','mast_pair_raised','mast_raised','mast_sector',
                   'airport_split','airport_split_raised','airport_opposed_raised']:raise ValueError(key)
    folder=out/key
    if (folder/'run.json').exists():raise ValueError('capture already finished')
    if shutil.disk_usage(ROOT).free<8e9:raise OSError('low disk')
    folder.mkdir(exist_ok=True,parents=True)
    sha=inputs()
    src=reference_folder(key)
    prior=read_json(src/'run.json')
    assert all(prior['sha256'][k]==v for k,v in sha.items())
    sha['reference']=hashlib.sha256((src/'run.json').read_bytes()).hexdigest()
    sha['mast_effect.py']=hashlib.sha256((ROOT/'mast_effect.py').read_bytes()).hexdigest()
    p=configuration(key)
    args=SimpleNamespace(label='mount',edge=1024,step_hz=12,cube=1536,electrons=0,scenic=True,
        airline=True,parked=True,layered=True,multi=True,planar=p['field']<=80,fps_cap=16)
    launch_capture(folder,args,sha,measure,140)
if __name__=='__main__':run(sys.argv[1])
