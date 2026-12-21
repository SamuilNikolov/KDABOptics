"""Follow-up trials for geometrically chosen field angles, separate from the initial sweep."""
import sys,time,hashlib,shutil,bridge,zlib
from optics import lens_from_record
from guarded_motion import GuardedMotion
from types import SimpleNamespace
from fisheye_layout import configure
from fisheye_run import out,drive,source_hashes,plan,launch_capture
from sitegeo import ROOT,save_json,read_json,np
from optics import axes

# Compare pitch at fixed field, add five degrees of overlap and check phase dependence.
trials={'repeat':(190,12,0),'low':(135,12,0),'balanced':(135,25,0),'reserve':(140,25,0),'phase':(135,25,15)}
def folder_for(name):return out/name/str(trials[name][0])
class MatchedInput:
    """Read-only tap of the live image buffer for the second detector.
    Never pass metadata containing the experiment plan or reports to either model.
    """
    def __init__(self,subscriber,model):
        self.sub=subscriber
        self.model=model
        self.stamp=-1
        self.seen={}
    def read(self,timeout):
        result=self.sub.read(timeout)
        m=result.meta
        assert 'aircraft' not in m and 'poses' not in m
        stamp=m['seek_stamp']
        if stamp<1:return result
        if stamp!=self.stamp:
            self.stamp=stamp
            self.run=GuardedMotion(self.model,[lens_from_record(m,j) for j in range(6)])
            self.count=0
        if self.count<30:
            result.bgr.flags.writeable=False
            start=time.perf_counter()
            tracks=self.run.step(result.bgr)
            duration=(time.perf_counter()-start)*1000
            self.seen[result.serial]=dict(frame=m['frame'],t=m['time_s'],camera_tracks=tracks,
                inference_ms=duration,sequence_index=self.count,crc=zlib.crc32(result.bgr))
            self.count+=1
        return result
    def stats(self):return self.sub.stats()
    def save(self,folder,record):
        for idx in range(len(record['windows'])):
            clip=read_json(folder/f'{idx:02d}.json')
            pair=[]
            for i,row in enumerate(clip['rows']):
                other=self.seen[row['serial']]
                assert row['frame']==other['frame'] and row['t']==other['t'] and i==other['sequence_index']
                if i==19:assert row['crc']==other['crc']
                pair.append(other)
            save_json(folder/f'{idx:02d}.paired.json',pair)

def run(name,seconds=111):
    fov,pitch,yaw=trials[name]
    folder=folder_for(name)
    if (folder/'run.json').exists():raise ValueError('already completed')
    if shutil.disk_usage(ROOT).free<6_000_000_000:raise ValueError('disk reserve')
    folder.mkdir(exist_ok=True,parents=True)
    hashes=source_hashes()
    assert hashes==read_json(out/'190/design.json')['sha256']
    extra={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in ('tilted_run.py','fisheye_layout.py','corroborate.py','guarded_motion.py')}
    args=SimpleNamespace(label='fisheye',cube=1536,edge=1024,step_hz=12,electrons=0)
    save_json(folder/'design.json',dict(fov=fov,pitch=pitch,yaw=yaw,sha256=hashes,additional_sources=extra,
                                      settings=vars(args),plan=plan()))
    def setup(sub,model,folder,noise):
        first=sub.read(55)
        assert first.meta['settled'] and not first.meta['rejected']
        configure(bridge.hub,None,pitch,yaw,t=0)
        start=time.monotonic()
        while time.monotonic()-start<5:
            meta=sub.read(2).meta
            if meta['accepted']!=6:continue
            assert meta['rejected']==0
            heading=read_json('Data/rig.json')['heading_deg']
            for i in range(6):
                cam=meta['cameras'][f'cam{i}']
                expected=axes(heading+60*i+yaw,pitch)
                assert abs(np.array([cam['forward'],cam['right'],cam['up']])-expected).max()<1.e-6
            tap=MatchedInput(sub,model)
            result=drive(tap,model,folder,noise)
            tap.save(folder,result)
            return result
        raise TimeoutError('rotations not received')
    launch_capture(folder,args,hashes,setup,seconds)
if __name__=='__main__':run(sys.argv[1])
