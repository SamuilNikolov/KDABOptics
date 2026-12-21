"""Directional paired eyes on original and disjoint event windows. Unattended local Unreal only."""
from mast_capture import (plan as baseline,reference,ROOT,save_json,read_json,
    np,hashlib,launch_capture,collect,SimpleNamespace,sys,shutil,inputs)
from airport_layout import design
from range_run import plan as early
from profile_run import windows
from mast_score import analyze

out=ROOT/'Results/Airport'
cases={key+suffix:(key,height,False) for key in ('split','opposed') for suffix,height in (('',1.5),('_raised',6))}
cases.update({'transfer_'+k:(k,6,True) for k in ['ring','approach','sector','split','opposed']})
def transfer():
    # Fixed in advance of inspecting these new times. Disjoint within each
    # target's circuit, not a new airport, airframe or meteorological sample.
    previous=early()+windows()
    all_windows=[]
    for name,info in read_json('Data/circuits.json')['tracks'].items():
        e=info['events']
        moments={'roll':e['rotation']-10,'climb':e['liftoff']+30,
                 'downwind':.25*e['downwind']+.75*e['base'],
                 'final':.75*e['final']+.25*e['flare'],
                 'rollout':e['touchdown']+4,'taxi':e['exit']+46}
        for phase,value in moments.items():
            t=(value-info['offset']-1.35)%info['period']
            for old in previous+all_windows:
                if old['subject']!=name:continue
                delta=abs(old['start_s']-t)
                assert min(delta,info['period']-delta)>3
            all_windows.append(dict(subject=name,phase=phase,start_s=t))
    return all_windows

def plan(key):
    name,h,hold=cases[key]
    p=baseline('raised' if name=='ring' else 'sector' if name=='sector' else 'pair')
    p.update(preset=name,transfer=hold,height_m=h,layout=design(name,h))
    if hold:p['windows']=transfer()
    return p

def hashes():
    sha=inputs()
    assert sha==read_json(reference/'135/plan.json')['sha256']
    for f in ['mast_capture.py','mast_layout.py','runway_pair.py','ring_control.py','airport_layout.py','airport_trial.py']:
        sha[f]=hashlib.sha256((ROOT/f).read_bytes()).hexdigest()
    return sha
def run(key):
    p=plan(key)
    folder=out/key
    if (folder/'run.json').exists():raise ValueError('complete')
    if shutil.disk_usage(ROOT).free<8e9:raise OSError('low disk')
    folder.mkdir(exist_ok=True,parents=True)
    sha=hashes()
    save_json(folder/'plan.json',dict(**p,sha256=sha))
    args=SimpleNamespace(label='mount',edge=1024,step_hz=12,cube=1536,electrons=0,scenic=True,
        airline=True,parked=True,layered=True,multi=True,planar=p['field']<=80,fps_cap=16)
    launch_capture(folder,args,sha,collect,245)
if __name__=='__main__':
    if sys.argv[1]=='run':run(sys.argv[2])
    elif sys.argv[1]=='verify':
        key=sys.argv[2]
        analyze(key,plan(key),out)
        m=read_json(out/key/'directional.json')
        print(key,m['support'],m['by_phase'],m['nominal'],m['directional'])
    else:raise ValueError('require run or verify')
