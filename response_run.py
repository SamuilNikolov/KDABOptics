"""Cross lens response and angular sampling on the held-out event times.
Do not use this to infer hardware performance of an actual calibrated lens.
"""
from sitegeo import ROOT,np,read_json,save_json
from profile_run import settings,preset,collect,launch_capture,SimpleNamespace,frozen
from response_capture import zero,mild,strong,out
import hashlib,shutil,sys

layouts=['tilted','equisolid','wide','equidistant','level135']
cases={'clear':zero,'mild':mild,'strong':strong}
root=out/'Trials'
jobs=[f'{k}_{q}' for q in cases for k in layouts]
def design(name):
    mode,level=name.split('_')
    assert name in jobs
    s=settings('tilted' if mode=='level135' else mode)
    if mode=='level135':s['pitch']=12
    return dict(**s,response=list(cases[level]))
def run(name):
    folder=root/name
    if (folder/'run.json').exists():raise ValueError('trial already exists')
    if shutil.disk_usage(ROOT).free<8e9:raise ValueError('insufficient disk')
    folder.mkdir(parents=True,exist_ok=True)
    files=['response_capture.py','response_run.py','Sim/Source/OpticsImaging/Private/ProjectLens.cpp',
           'Sim/Source/KDABOptics/OpticsFeed.cpp','Sim/Source/KDABOptics/Articulation.cpp']
    hashes=frozen()
    hashes.update({f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files})
    if name!=jobs[0]:assert hashes==read_json(root/jobs[0]/'plan.json')['sha256']
    save_json(folder/'plan.json',dict(**design(name),sha256=hashes))
    args=SimpleNamespace(label='response',edge=1024,cube=1536,electrons=0,step_hz=12)
    launch_capture(folder,args,hashes,collect,92)
if __name__=='__main__':run(sys.argv[1])
