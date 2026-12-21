"""How much apparent displacement would a common origin introduce?
Analysis only. The UE six-camera ring retains its real mount separation."""
from night_report import ROOT,read,export
from flight import Fleet
from optics import lens_from_record,axes,np
def measure():
    rows=[]
    fleet=Fleet()
    for path in sorted(ROOT.glob('P_ring*/00_B739_ring/trial.json')):
        folder=path.parent
        if read(folder.parent/'state.json',{}).get('stage')!='complete':continue
        rec=read(path)
        eyes=[lens_from_record(dict(edge=rec['edge'],cameras=rec['lenses']),i,True) for i in range(6)]
        common=np.mean([e.eye for e in eyes],axis=0)
        t=np.loadtxt(folder/'timestamps.csv',delimiter=',',skiprows=1)[:,3]
        pose=fleet.at(t)['B739']
        world=pose[:,:3]+np.array([axes(*r)[2] for r in pose[:,3:6]])*4.7
        shift=[];valid=0;flips=0
        for eye in eyes:
            uv,ok=eye.project(world)
            uv2,ok2=eye.project(world+(eye.eye-common))
            shift.extend(np.linalg.norm((uv2-uv)[ok&ok2],axis=1))
            flips+=np.count_nonzero(ok!=ok2)
            valid+=np.count_nonzero(ok)
        rows.append(dict(run=folder.parent.name,actor='B739',n=len(t),center_observations=valid,
            radius_m=round(float(np.linalg.norm(eyes[0].eye-common)),6),
            max_shift_px=round(float(np.max(shift)),4),median_shift_px=round(float(np.median(shift)),4),
            visibility_changes=flips))
    export('mount_sensitivity.csv',rows)
    return rows
if __name__=='__main__':print(measure())
