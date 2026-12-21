"""Throttle a deterministic replay only when GPU production outruns the two-frame observer.

This leaves the synthetic timestep, renderer configuration and inference unchanged.
It is a separate runner to preserve the frozen observation pipeline. Record the
altered wall-clock limit in run.json and the exact additional driver hash.
"""
from mount_run import out,hashes,design,collect,SimpleNamespace,read_json,save_json
from range_run import ROOT,Subscriber,Classifier,np
import time,subprocess,sys,os,re,hashlib,shutil,traceback

from session_guard import one_session

@one_session
def launch(name):
    folder=out/name
    if (folder/'run.json').exists():raise ValueError('capture exists')
    if shutil.disk_usage(ROOT).free<8e9:raise ValueError('disk reserve')
    folder.mkdir(parents=True,exist_ok=True)
    sha=hashes()
    assert sha==read_json(out/'site/plan.json')['sha256']
    d=design(name)
    save_json(folder/'plan.json',dict(**d,sha256=sha))
    if name not in ('cached_clear','cached','offset','offset190','bare'):raise ValueError('unsupported case')
    limit=595 if name.startswith('offset') else 105
    cap=16
    driver_sha=hashlib.sha256((ROOT/'mount_paced.py').read_bytes()).hexdigest()
    model=Classifier()
    model(np.zeros((2,3,24,24),'f'))
    path=folder/'run.log'
    cmd=['C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe',
        str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash',
        '-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsStream',
        '-OpticsEdge=1024',f"-OpticsCube={d['cube']}",'-ReplayRate=0',f'-OpticsLabSeconds={limit}',
        f'-OpticsLabParent={os.getpid()}','-OpticsStreamHz=12','-OpticsGrid=2','-OpticsScenic','-OpticsAirline',
        '-OpticsStepHz=12',f'-ExecCmds=t.MaxFPS {cap}']
    if not d['parked']:cmd.append('-OpticsNoParking')
    if d['planar']:cmd.append('-OpticsPlanar')
    if d['layered']:cmd.append('-OpticsLayered')
    with path.open('wb') as log:
        job=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until=time.monotonic()+65
            while ('Optics stream pid=%d '%job.pid).encode() not in path.read_bytes():
                if job.poll() is not None or time.monotonic()>until:raise RuntimeError('stream startup failure')
                time.sleep(.1)
            with Subscriber(job.pid) as sub:result=collect(sub,model,folder,0)
        except Exception:
            traceback.print_exc()
            raise
        finally:job.wait(timeout=limit+105)
    events=path.read_text(errors='replace')
    assert job.returncode==0 and 'Optics bounded lab ending' in events
    m=re.search(r'Optics stream sent=(\d+) dropped=(\d+) pending=(\d+) requested=(\d+)',events)
    result['producer']=dict(zip(('published','dropped','pending','requested'),map(int,m.groups())))
    result.update(sha256=sha,wall_clock_cap=cap,driver_sha256=driver_sha)
    save_json(folder/'run.json',result)
    print(result['latency_ms'],result['producer'])
if __name__=='__main__':launch(sys.argv[1])
