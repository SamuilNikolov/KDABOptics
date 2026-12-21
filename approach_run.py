"""Fixed-view evaluation. Save the actual sensor luminance for repeatable, paired inference.
Detection, association and truth checks happen after the Unreal process ends.
"""
from range_run import launch_capture,save_crop
from verify_stream import pct
from sitegeo import ROOT,np,read_json,save_json
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from gray_sequence import Writer
import cv2,hashlib,time,zlib,shutil
import runway_pair,bridge
out=ROOT/'Results'/'Approach'
def plan():
    plans=[]
    for name,spec in read_json('Data/circuits.json')['tracks'].items():
        events=spec['events']
        for phase,s in [('early',events['liftoff']+5),('climb',events['liftoff']+11),
                ('base',events['final']-7),('inbound',events['flare']-24),
                ('approach',events['flare']-11),('final',events['flare']-3)]:
            plans.append(dict(subject=name,phase=phase,start_s=(s-spec['offset']-2.95)%spec['period']))
    return plans

def drive(sub,model,folder,noise):
    f=sub.read(50)
    runway_pair.configure(runway_pair.approach)
    start=time.perf_counter()
    while not runway_pair.ready(f.meta,True,runway_pair.approach):
        if time.perf_counter()-start>5:raise TimeoutError('lens configuration')
        f=sub.read(2)
    windows=[];latency=[];size=0
    with ThreadPoolExecutor(2) as pool:
        for index,item in enumerate(plan()):
            if (folder/f'{index:02d}.json').exists():
                prior=read_json(folder/f'{index:02d}.json')
                assert prior['plan']==item
                rows=prior['history']+prior['rows']
                assert len(rows)==42
                dt=np.diff([r['t'] for r in rows])
                count=(folder/f'{index:02d}.gray').stat().st_size
                size+=count+(folder/f'{index:02d}.png').stat().st_size
                windows.append(dict(index=index,**item,hz=float(1/dt.mean()),max_gap=float(dt.max()),
                         skipped=sum(r['skip'] for r in rows[1:]),bytes=count,resumed=True))
                continue
            stamp=index+1
            bridge.hub.push('replay','fleet',dict(t=stamp,seconds=item['start_s'],rate=1))
            path=folder/f'{index:02d}.gray'
            rows=[]
            start=time.perf_counter()
            pending=None
            picture=None
            with Writer(path,1024) as collection:
                while len(rows)<42:
                    if time.perf_counter()-start>8:raise TimeoutError('frame coverage')
                    f=sub.read(2)
                    m=f.meta
                    if m['seek_stamp']!=stamp:continue
                    assert 'aircraft' not in m and 'poses' not in m and m['settled'] and m['loaded_percent']>=99.99
                    assert runway_pair.ready(m,True,runway_pair.approach)
                    if not rows:
                        calibration={k:m[k] for k in ('edge','cube','grid','shutter_ms','cameras','weather')}
                        assert m['time_s']<item['start_s']+.4
                    else:
                        assert m['cameras']==calibration['cameras'] and m['time_s']>rows[-1]['t']
                        rows[-1]['crc_y']=pending.result(timeout=2)
                    gray=cv2.cvtColor(f.bgr,cv2.COLOR_BGR2GRAY)
                    pending=pool.submit(collection.append,gray)
                    latency.append(1000*(time.perf_counter()-f.captured))
                    row=dict(frame=m['frame'],t=m['time_s'],skip=f.skipped,serial=f.serial)
                    if len(rows)==31:
                        picture=pool.submit(save_crop,folder/f'{index:02d}.png',f.bgr)
                        row['crc']=zlib.crc32(f.bgr)
                    rows.append(row)
                rows[-1]['crc_y']=pending.result(timeout=2)
            picture.result(timeout=3)
            size+=path.stat().st_size+(folder/f'{index:02d}.png').stat().st_size
            if size>950_000_000:raise ValueError('clip set exceeded storage budget')
            data=dict(plan=item,calibration=calibration,history=rows[:12],rows=rows[12:])
            save_json(folder/f'{index:02d}.json',data)
            dt=np.diff([r['t'] for r in rows])
            windows.append(dict(index=index,**item,hz=float(1/dt.mean()),max_gap=float(dt.max()),
                         skipped=sum(r['skip'] for r in rows[1:]),bytes=path.stat().st_size))
            print(index,item['phase'],round(windows[-1]['hz'],2),size,flush=True)
    return dict(windows=windows,latency_ms=pct(latency) if latency else {},stats=sub.stats(),image_bytes=size)

if __name__=='__main__':
    out.mkdir(parents=True,exist_ok=True)
    if (out/'run.json').exists() or shutil.disk_usage(ROOT).free<6_000_000_000:
        raise ValueError('existing run or insufficient capacity')
    args=SimpleNamespace(label='direct',edge=1024,cube=1536,electrons=0)
    files=[ROOT/k for k in ['approach_run.py','gray_sequence.py','range_run.py','runway_pair.py','Data/circuits.json',
                            'Sim/Content/KDABTiles/tileset.json','Results/Studies/proposal_weights.npz']]
    digests={k.name:hashlib.sha256(k.read_bytes()).hexdigest() for k in files}
    if (out/'plan.json').exists():
        frozen=read_json(out/'plan.json')
        assert frozen['plan']==plan() and frozen['aims']==[list(q) for q in runway_pair.approach]
        assert all(digests[key]==h for key,h in frozen['sha256'].items() if key!='approach_run.py')
        assert frozen['settings']==vars(args)
        frozen['sha256']['resume.py']=digests['approach_run.py']
        digests=frozen['sha256']
        if (out/'run.log').exists():
            assert 'Optics bounded lab ending' in (out/'run.log').read_text(errors='replace')
            (out/'run.log').rename(out/'first.log')
    save_json(out/'plan.json',dict(plan=plan(),settings=vars(args),aims=runway_pair.approach,sha256=digests))
    remaining=sum(not (out/f'{i:02d}.json').exists() for i in range(len(plan())))
    launch_capture(out,args,digests,drive,min(180,20+6*remaining))
