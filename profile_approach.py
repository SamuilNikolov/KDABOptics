"""Offscreen-only controlled profile at the same replay instant for cache comparisons."""
from sitegeo import ROOT,read_json,save_json,np
from stream import Subscriber
from range_run import save_crop
import time,re,subprocess,os,argparse,bridge,runway_pair,csv
out=ROOT/'Results/Profile'
csvpath=ROOT/'Sim/Saved/Profiling/CSV'

def capture(sub,folder):
    f=sub.read(70)
    assert 'aircraft' not in f.meta and 'poses' not in f.meta
    runway_pair.configure(runway_pair.approach)
    def settled(stamp):
        start=time.monotonic()
        while True:
            f=sub.read(8)
            if time.monotonic()-start>18:raise TimeoutError('scene not acknowledged')
            if (runway_pair.ready(f.meta,True,runway_pair.approach) and f.meta['settled']
                    and f.meta['weather'].get('clouds',{}).get('t',-1)==stamp):return f
    results=[]
    for name,stamp in [('clear',-1),('cloud',0)]:
        started=time.perf_counter()
        if stamp==0:bridge.hub.push('clouds','site',bridge.read('clouds.json')['broken'])
        f=settled(stamp)
        settled_s=time.perf_counter()-started
        for _ in range(3):f=settled(stamp)
        rows=[]
        for i in range(44):
            f=settled(stamp)
            assert abs(f.meta['time_s']-950.9)<1e-5 and f.meta['loaded_percent']>=99.99
            rows.append([f.serial,f.meta['frame'],f.captured,1000*(time.perf_counter()-f.captured),f.skipped])
            if i in (1,40):
                save_crop(folder/f'{name}{i}.png',f.bgr)
                save_json(folder/f'{name}{i}.json',f.meta)
        mat=np.asarray(rows)
        dt=np.diff(mat[:,2])/np.diff(mat[:,1])
        row=dict(stage=name,settled_s=settled_s,raw=rows,hz=float(1/dt.mean()),frame_ms=np.percentile(dt*1000,[50,95]).tolist(),
            latency_ms=np.percentile(mat[:,3],[50,95]).tolist(),skips=int(mat[:,4].sum()))
        print(name,row['hz'],row['frame_ms'],row['latency_ms'],flush=True)
        results.append(row)
    return results

def parse_csv(path):
    with path.open(encoding='utf-8-sig',errors='replace') as f:
        rows=list(csv.reader(f))
    header=rows[0]
    summary={}
    for n,k in enumerate(header):
        if any(q in k.lower() for q in ('frametime','gpu','renderthread','gamethread','rhithread','render thread')):
            vals=[]
            for row in rows[40:]:
                if n>=len(row):continue
                try:vals.append(float(row[n]))
                except ValueError:continue
            if len(vals)>10 and max(vals)>0:summary[k]=np.percentile(vals,[50,95]).tolist()
    print(path.name,list(summary.items())[:8])
    return summary

def run(args):
    folder=out/args.mode
    folder.mkdir(parents=True,exist_ok=True)
    before=set(csvpath.glob('*.csv'))
    cmd=['C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe',
         str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash',
         '-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsStream','-OpticsDetail',
         '-OpticsEdge=1024','-OpticsCube=1536','-ReplayRate=0','-ReplayStart=950.9','-ExecCmds=CsvProfile Frames=169',
         '-OpticsLabSeconds=39',f'-OpticsLabParent={os.getpid()}','-OpticsStreamHz=60','-OpticsGrid=2']
    if args.mode!='full':cmd.append('-OpticsLayered')
    if args.mode in ('cached','snapshot','exercise','warmup'):cmd.append('-OpticsCacheDetail')
    callback=capture
    if args.mode=='exercise':
        from detail_exercise import exercise
        callback=exercise
        cmd.remove('-ExecCmds=CsvProfile Frames=169')
    path=folder/'game.log'
    with path.open('wb') as log:
        job=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until=time.monotonic()+75
            while ('Optics stream pid=%d '%job.pid).encode() not in path.read_bytes():
                if job.poll() is not None or time.monotonic()>until:raise RuntimeError('stream startup failure')
                time.sleep(.12)
            with Subscriber(job.pid) as sub:rows=callback(sub,folder)
        finally:job.wait(timeout=145)
    events=path.read_text(errors='replace')
    assert job.returncode==0 and 'Optics bounded lab ending' in events
    m=re.search(r'Optics stream sent=(\d+) dropped=(\d+) pending=(\d+) requested=(\d+)',events)
    producer=dict(zip(('published','dropped','pending','requested'),map(int,m.groups())))
    files=set(csvpath.glob('*.csv'))-before
    data={p.name:parse_csv(p) for p in files}
    save_json(folder/'profile.json',dict(mode=args.mode,stages=rows,producer=producer,unit=data))
    print(producer)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['full','layered','cached','snapshot','exercise','warmup'])
    run(parser.parse_args())
