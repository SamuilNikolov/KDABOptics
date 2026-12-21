"""One-command, time-bounded, local KDAB optics lab. Leaves the desktop alone."""
import argparse,threading,subprocess,time,os,sys
from collections import Counter,deque
import numpy as np
import cv2
import bridge,fisheye_layout,optical_calibration
from live_vision import Vision
from sitegeo import ROOT,llh,save_json
from flight import Fleet

def demonstration(hub,fleet):
    # This optional local report generator is isolated from the tracker.
    # Supply 20 Hz nominal reports for the circuit, never via the pose socket.
    with hub.lock:
        epoch=hub.cache.get(('replay','fleet'),{}).get('t',-1)
    snapshot=hub.vision.snapshot()
    frame=snapshot['latest']
    if not frame or frame['seek_stamp']!=epoch or snapshot['status']!='running':return
    t=frame['time_s']
    with hub.lock:
        last=hub.samples['A320neo'][-1]['t'] if hub.samples['A320neo'] else t-.05
    base=max(t-.1,last+.05)
    times=np.arange(base,t+.85,.05)
    if not len(times):return
    for name,samples in fleet.at(times).items():
        for moment,(lon,lat,h) in zip(times,llh(samples[:,:3])):
            if not hub.offer_demo(epoch,name,dict(t=float(moment),lon=float(lon),lat=float(lat),h=float(h))):
                return

from session_guard import one_session

def viewer_args(args):
    if not (args.monitor or args.save_monitor):return []
    command=[sys.executable,str(ROOT/'scope.py')]
    if args.save_monitor:return command+['--save']
    if args.rooftop:
        command.extend(['--control','--radius',str(args.ring_radius)])
        if args.mast_height!=1.5:command.extend(['--height',str(args.mast_height)])
        if args.roof_layout:command.append('--airport')
    return command

@one_session
def run(args):
    out=ROOT/'Results/Streams'
    out.mkdir(exist_ok=True,parents=True)
    path=out/'lab.log'
    exe='C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
    cmd=[exe,str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash',
         '-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsStream',
         f'-OpticsEdge={args.edge}',f'-OpticsCube={args.cube}',f'-ReplayStart={args.start}','-ReplayRate=1',
         f'-OpticsLabSeconds={args.seconds}',f'-OpticsLabParent={os.getpid()}',f'-OpticsStreamHz={args.hz}']
    if args.layered:cmd.append('-OpticsLayered')
    if args.multi_cube:cmd.append('-OpticsMultiCube')
    if args.airline:cmd.append('-OpticsAirline')
    if args.scenic:cmd.append('-OpticsScenic')
    if args.no_parked:cmd.append('-OpticsNoParking')
    if args.paced:cmd.append('-OpticsSampleOnly')
    if args.low_latency:cmd.append('-ExecCmds=r.OneFrameThreadLag 0')
    if args.planar:cmd.append('-OpticsPlanar')
    if args.direct:cmd.append('-OpticsDetail')
    if args.cache_direct:cmd.append('-OpticsCacheDetail')
    cmd.append(f'-OpticsGrid={args.grid}')
    hub=bridge.hub
    fleet=Fleet() if args.demo else None
    hub.demo=args.demo
    timing=deque(maxlen=4096)
    seen=Counter()
    measurements=Counter()
    measured=0
    proposals=0
    with bridge.ThreadingHTTPServer(('127.0.0.1',49009),bridge.Handler) as service,path.open('wb') as f:
        vision=hub.vision=Vision(hub,bridge.fleet,args.clock,history_stride=args.history_stride,paired_motion=args.paired_motion,
            isolate_cameras=args.isolate_cameras,compact=args.ring_radius>0 or args.multi_cube,adaptive_noise=args.adaptive_noise)
        job=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        start=time.monotonic()
        running=False
        last=None
        count=0
        next_status=0.
        viewer=viewer_args(args)
        screen=None
        try:
            while job.poll() is None:
                now=time.monotonic()
                if not running:
                    if now-start>100:raise TimeoutError('no optical stream')
                    if ('Optics stream pid=%d '%job.pid).encode() in path.read_bytes():
                        if args.runway_pair or args.approach_pair:
                            from runway_pair import configure,aims,approach
                            configure(approach if args.approach_pair else aims)
                        if args.roof_layout:
                            from airport_layout import design
                            hub.push('layout','rig',design(args.roof_layout,args.mast_height,t=1))
                        elif args.ring_radius or args.fisheye_fov or args.fisheye_pitch is not None or args.fisheye_yaw:
                            fields=None if args.projection else args.fisheye_fov
                            for kind,name,row in fisheye_layout.commands(fields,args.fisheye_pitch,args.fisheye_yaw,radius=args.ring_radius):
                                if kind=='camera':row['up']+=args.mast_height-1.5
                                hub.push(kind,name,row)
                            if args.projection:
                                for j,field in enumerate(args.fisheye_fov):
                                    hub.push('calibration',f'cam{j}',optical_calibration.preset(args.projection,field))
                            if args.fisheye_fov:
                                print(fisheye_layout.describe(args.fisheye_fov,12 if args.fisheye_pitch is None else args.fisheye_pitch),flush=True)
                        if args.clouds:
                            hub.push('clouds','site',bridge.read('clouds.json')[args.clouds])
                        if args.response:
                            for j in range(6):
                                hub.push('response',f'cam{j}',dict(zip(bridge.response_keys,[1,*args.response])))
                        if args.sensor_noise:
                            for j in range(6):
                                hub.push('noise',f'cam{j}',dict(t=1,electrons=args.sensor_noise,read_e=3,seed=101+j))
                        vision.start(job.pid)
                        running=True
                        threading.Thread(target=service.serve_forever,daemon=True).start()
                        print('Local lab running at http://127.0.0.1:49009/v1/vision',flush=True)
                    else:
                        time.sleep(.1)
                        continue
                snap=vision.snapshot()
                if snap['error']:raise RuntimeError(snap['error'])
                row=snap['latest']
                if row and row['serial']!=last:
                    last=row['serial']
                    count+=1
                    seen[row['phase']]+=1
                    proposals+=len(row['objects'])
                    if row['phase']=='monitoring':
                        measured+=1
                        measurements.update(k for k,q in row['tracks'].items() if q['state']=='measured')
                    timing.append([row['latency_ms'],row['analysis_ms'],len(row.get('withheld_lenses',[])),
                                   row['captured'],row['serial'],row['publish_ms'],row['receive_ms'],row['dispatch_ms']])
                    if fleet is not None:demonstration(hub,fleet)
                    if viewer and screen is None and (args.monitor or count>=min(22,2*args.hz)):
                        screen=subprocess.Popen(viewer,creationflags=subprocess.CREATE_NO_WINDOW)
                    if screen is not None and screen.poll() not in (None,0):
                        print('Viewer failed. The independent optical lab is still running.',flush=True)
                        viewer=[]
                        screen=None
                    if now>=next_status:
                        print(f"Frame {row['frame']}    {row['time_s']:.2f} s    {row['phase']}    {len(row['objects'])} proposals    {row['latency_ms']:.0f} ms",flush=True)
                        next_status=now+2.
                if now-start>args.seconds+145:raise TimeoutError('lab exceeded time bound')
                time.sleep(.01)
        finally:
            if running:service.shutdown()
            vision.close()
        if job.returncode!=0 or not count or b'Optics bounded lab ending' not in path.read_bytes():
            raise RuntimeError('lab did not finish cleanly, see Results/Streams/lab.log')
        snapshot=vision.snapshot()
        with vision.lock:
            snapshot['events']=list(vision.events)
            snapshot['calibration']=vision.capture
            frame=vision.image
        summary=dict(phases=seen,monitoring=measured,measured_by_id=measurements,objects=proposals,
                     recent_frames=len(timing),latency_ms=np.percentile(timing,[50,95],axis=0)[:,0].tolist(),
                     analysis_ms=np.percentile(timing,[50,95],axis=0)[:,1].tolist(),
                     withheld_lens_frames=int(np.sum(np.asarray(timing)[:,2])))
        if len(timing)>1:
            sample=np.asarray(timing)
            steps=np.diff(sample[:,3])
            summary.update(observed_hz=float(len(steps)/steps.sum()),capture_interval_ms=np.percentile(steps*1000,[5,50,95]).tolist(),
                serial_gaps=int(sample[-1,4]-sample[0,4]+1-len(sample)),
                publish_ms=np.percentile(sample[:,5],[50,95]).tolist(),receive_ms=np.percentile(sample[:,6],[50,95]).tolist(),
                dispatch_ms=np.percentile(sample[:,7],[50,95]).tolist())
        save_json(out/'lab.json',dict(snapshot,observed_frames=count,settings=vars(args),summary=summary))
        print(summary)
        cv2.imencode('.png',frame)[1].tofile(out/'LabPreview.png')
        print('Lab stopped. Final frame in Results/Streams/LabPreview.png',flush=True)

def parse_options(argv=None):
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument('--rooftop',action='store_true',help='Detailed MicaPlex site with six separated, cached 135 degree views near the 737 pass')
    p.add_argument('--mast-height',type=float,default=1.5,help='Virtual optical height in metres above the estimated roof, with --rooftop')
    p.add_argument('--sensor-noise',type=int,default=0,help='Add shot and 3 electron read noise. Enter electrons per linear signal unit, e.g. 8000.')
    p.add_argument('--adaptive-noise',action='store_true',help='Experimental adaptive threshold for noisy images. Enables paired motion.')
    view=p.add_mutually_exclusive_group()
    view.add_argument('--monitor',action='store_true',help='Open the optional desktop viewer. With --rooftop, press F to cycle lens presets.')
    view.add_argument('--save-monitor',action='store_true',help='Save a monitoring snapshot without opening a window')
    p.add_argument('--seconds',type=int,default=120)
    p.add_argument('--edge',type=int,default=1024)
    p.add_argument('--cube',type=int,default=1024)
    p.add_argument('--grid',type=int,choices=[1,2,3,4],default=1)
    p.add_argument('--hz',type=int,default=12)
    p.add_argument('--start',type=float,default=8.25)
    p.add_argument('--history-stride',type=int,choices=[1,2,3],default=1)
    p.add_argument('--clock',choices=['capture','scene','poses'],default='scene')
    p.add_argument('--layered',action='store_true',help='Faster preview without moving ground shadows')
    p.add_argument('--multi-cube',action='store_true',help='Cache a separate background cube for each distinct eye in layered mode')
    p.add_argument('--demo',action='store_true',help='Generate nominal local reports from the circuit schedule')
    p.add_argument('--clouds',choices=list(bridge.read('clouds.json')),help='Add a synthetic volumetric cloud layer')
    p.add_argument('--direct',action='store_true',help='Use dedicated HDR captures on lenses with FOV through 80 degrees')
    p.add_argument('--cache-direct',action='store_true',help='Cache scenery for the first two narrow views during layered previews')
    layouts=p.add_mutually_exclusive_group()
    from airport_layout import names
    layouts.add_argument('--roof-layout',choices=names,help='With --rooftop, set a fixed six-lens layout and enable in-flight layout controls')
    layouts.add_argument('--runway-pair',action='store_true',help='Two fixed 46 degree runway views and four wide sensors')
    layouts.add_argument('--approach-pair',action='store_true',help='Two fixed 30 degree approach views and four wide sensors')
    layouts.add_argument('--fisheye-fov',type=fisheye_layout.angles,metavar='DEGREES',
                         help='Full circular field in degrees. Use one value for all six or a comma-separated list for cam0 through cam5')
    p.add_argument('--projection',choices=optical_calibration.profiles,help='Set radial projection for a ring with explicit --fisheye-fov')
    p.add_argument('--fisheye-pitch',type=float,metavar='DEGREES',help='Elevation of each optical axis in the six-camera ring')
    p.add_argument('--ring-radius',type=float,default=0.,metavar='METRES',help='Place six optical centers around the mount at 0 to 0.25 m radius')
    p.add_argument('--planar',action='store_true',help='Use one perspective per eye through 145 degrees. Cache six backgrounds when layered.')
    p.add_argument('--fisheye-yaw',type=float,default=0.,metavar='DEGREES',help='Rotate the six individual axes clockwise about the mount')
    p.add_argument('--paced',action='store_true',help='Skip optical draws between requested samples in offscreen mode')
    p.add_argument('--airline',action='store_true',help='Enable the illustrative Delta-inspired B739 finish')
    p.add_argument('--scenic',action='store_true',help='Use the enhanced local airport tiles and parked aircraft')
    p.add_argument('--no-parked',action='store_true',help='Omit the static traffic in the enhanced scenery')
    p.add_argument('--response',nargs=4,type=float,metavar=('CENTER','RIM','EV_LOSS','FRINGE'),
                   help='Center and rim blur sigma in pixels, edge light loss in stops, red displacement in pixels')
    p.add_argument('--low-latency',action='store_true',help='Reduce game-thread lead for this process. Can lower peak throughput.')
    p.add_argument('--isolate-cameras',action='store_true',help='Clear changed camera histories while retaining unaffected image locks')
    p.add_argument('--paired-motion',action='store_true',help='Allow calibrated cross-lens support for faint persistent motion')
    if '--rooftop' in (sys.argv[1:] if argv is None else argv):
        p.set_defaults(start=470.,scenic=True,airline=True,grid=2,hz=12,layered=True,multi_cube=True,
                       paired_motion=True,ring_radius=.12,low_latency=True,paced=True,fisheye_pitch=25.)
    args=p.parse_args(argv)
    if args.roof_layout and not args.rooftop:p.error('--roof-layout requires --rooftop')
    if args.mast_height!=1.5 and not args.rooftop:p.error('--mast-height requires --rooftop')
    if not .5<=args.mast_height<=10:p.error('use a mast height from 0.5 to 10 m')
    if args.sensor_noise and not 64<=args.sensor_noise<=1000000:p.error('sensor noise scale must be 64 to 1000000, or 0 for off')
    if args.adaptive_noise:args.paired_motion=True
    if args.rooftop:
        if args.approach_pair or args.runway_pair:p.error('choose the rooftop ring or a dedicated pair')
        if args.roof_layout:
            if args.planar or args.projection or args.fisheye_pitch!=25 or args.fisheye_yaw or args.ring_radius!=.12:
                p.error('named layouts fix the sensor pose, radius, projection and rendering mode')
            args.direct=True
            args.cache_direct=True
            args.fisheye_pitch=None
        elif args.fisheye_fov is None:args.fisheye_fov=(135.,)*6
    if args.no_parked and not args.scenic:p.error('--no-parked requires --scenic')
    if args.multi_cube and not args.layered:p.error('--multi-cube requires --layered')
    if args.response:
        try:bridge.validate('response','cam0',dict(zip(bridge.response_keys,[1,*args.response])))
        except ValueError as exc:p.error(str(exc))
    if not 0<=args.ring_radius<=.25:p.error('ring radius must be 0 to 0.25 m')
    if args.planar:
        if not args.fisheye_fov or max(args.fisheye_fov)>145:p.error('planar requires explicit --fisheye-fov values of 145 degrees or less')
        args.direct=True
        if args.layered:args.cache_direct=True
    if (args.approach_pair or args.runway_pair) and (args.ring_radius or args.fisheye_pitch is not None or args.fisheye_yaw):
        p.error('ring angles cannot be combined with a runway or approach pair')
    if args.fisheye_pitch is not None and not -90<=args.fisheye_pitch<=90:p.error('invalid fisheye pitch')
    if not -180<=args.fisheye_yaw<=180:p.error('invalid fisheye yaw')
    if args.projection:
        if not args.fisheye_fov:p.error('specify --fisheye-fov with --projection')
        for field in args.fisheye_fov:
            try:optical_calibration.preset(args.projection,field)
            except ValueError as e:p.error(str(e))
    if args.paired_motion and args.history_stride!=1:p.error('paired motion needs unit history stride')
    if args.cache_direct and not (args.layered and args.direct):p.error('cache-direct needs --layered and --direct')
    if not 5<=args.seconds<=36000 or not 1<=args.hz<=90 or not 0<=args.start<=1e8:p.error('invalid time or rate')
    if not 256<=args.edge<=1536 or not 256<=args.cube<=(1536 if args.layered else 2048):p.error('invalid sensor or cube dimensions')
    if args.demo and args.clock!='scene':p.error('the demo requires scene timestamps')
    return args

if __name__=='__main__':
    try:run(parse_options())
    except KeyboardInterrupt:print('Stopping the lab. The offscreen child checks parent liveness once a second.')
