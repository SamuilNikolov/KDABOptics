"""KDAB live optical trials. No classifiers. All measurements from the UE feed."""
from sitegeo import ROOT,save_json,read_json
from types import SimpleNamespace
from pathlib import Path
from time import time,monotonic,perf_counter
from datetime import datetime,timezone
import cv2,numpy as np,sys,argparse,math,shutil,subprocess,os
import weather_studio as w, bridge
from runway_views import snap,credited,attribution,setup_subject,departures
from flight import Fleet
BASE=ROOT/'Results'/'Overnight'
STOP=datetime(2026,12,21,6,tzinfo=timezone.utc).timestamp()
def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def status(a,label,**details):
    state=dict(timestamp=now(),stage=label,pid=os.getpid(),**details)
    save_json(a.out/'state.json',state)
    print(state,flush=True)
def flags(a):
    if a.dense and ((a.plates or a.active)>2 or a.cube>1536):raise ValueError('dense plates limited to two cameras')
    if a.leaf and not a.crown:raise ValueError('alternate materials require crown geometry')
    if (a.roof or a.meadow or a.cables or a.sheds or a.boughs or a.woodline or a.mown or a.fabric) and not (a.copse and a.crown and not a.offline):
        raise ValueError('local finish overrides require --crown --copse with the streamed scene')
    switches=dict(Planar=a.planar,Finish=a.finish,Crown=a.crown,Contact=a.contact,Dense=a.dense,
                  Horizon=a.horizon,Copse=a.copse,CropTransfer=a.compact,Meadow=a.meadow,Roof=a.roof,Cables=a.cables,
                  Parallax=a.parallax,FleetAA=a.fleet_aa,Sheds=a.sheds,Drift=a.drift,Boughs=a.boughs,Diffuse=a.diffuse,
                  Woodline=a.woodline,Mown=a.mown,Fabric=a.fabric,Lamps=a.lamps,Park=a.park,Supports=a.supports,Lot=a.lot,
                  Patina=getattr(a,'patina',False),
                  SteadySite=a.steady_site,Terminal=a.terminal,Solar=getattr(a,'solar',False),
                  IntegratedSun=getattr(a,'integrated_sun',False),FanFinish=getattr(a,'fan_finish',False))
    paint=getattr(a,'diamond_paint',None)
    if getattr(a,'edge',None)==3840:
        switches['SingleUHD']=True
        switches['WindowUHD']=getattr(a,'window_uhd',False)
    if getattr(a,'diamond_step',False):
        switches['MatchNoise']=True
        switches['StepHz=30']=True
    return ([f'-OpticsDiamondPaint={paint}'] if paint else [])+[f'-OpticsActive={a.active}',f'-OpticsPlates={a.plates or a.active}',f'-OpticsLeaf={a.leaf}',
        f'-OpticsWet={a.wet}',f'-OpticsShimmer={a.shimmer}',f'-OpticsRidge={a.ridge}',f'-OpticsDropMS={a.drop_ms}',
        f'-OpticsShutterMs={a.shutter_ms}',f'-OpticsTemporal={a.temporal}',f'-OpticsShoulder={a.shoulder}',
        f'-OpticsSampleSync={a.sample_sync}',f'-OpticsInset={a.inset}',f'-OpticsFleetCube={a.fleet_cube}',
        f'-OpticsReadoutMs={a.readout_ms}',f'-OpticsCloudStudy={getattr(a,"cloud_study",0)}',
        f'-OpticsDiskEV={getattr(a,"disk_ev",0.)}',
        f'-OpticsVeil={getattr(a,"veil",0.)}',f'-OpticsAisle={getattr(a,"aisle",0)}']+[
        '-Optics'+key for key,on in switches.items() if on]
def port(k,v,**row):
    stamp=time()
    bridge.hub.push(k,v,dict(t=stamp,**row))
    return stamp
def replay(t,rate):return port('replay','fleet',seconds=float(t),rate=rate)
def setup(a,k,radius):
    a.subject=k
    a.radius=radius
    w.subject_fields=(departures[k][1],24)
    t=setup_subject(a)
    packet=w.config(preset=a.preset,hour=a.hour,fog_density=a.fog,field=a.field,sky_factor=a.fill,rain=a.rain,
                    east_mps=a.east_mps,north_mps=a.north_mps,coverage=a.cloud_cover,density=a.cloud_density)
    if a.compensation:
        for channel,ident,values in packet:
            if channel=='lens':
                values['ev']-=a.compensation
                bridge.validate(channel,ident,dict(t=1,**values))
    stamp=w.submit(packet)
    for i in range(6):
        port('response','cam'+str(i),sigma_center_px=a.psf,sigma_rim_px=a.rim,falloff_ev=a.falloff,fringe_px=a.fringe)
        if a.electrons:port('noise','cam'+str(i),electrons=a.electrons,read_e=a.read,seed=70241+i)
    return t,stamp
def wait_ready(a,sub,t,stamp):
    n=0;start=monotonic();note=start
    while monotonic()<a.end:
        f=sub.read(90);m=f.meta
        if m['rejected']:raise ValueError(('rejected',m['rejected']))
        ready=m['settled'] and abs(m['time_s']-t)<.002 and m['weather']['t']>=stamp-.001
        if a.hybrid:ready=ready and m.get('hybrid_ready') and m['google_progress']>=99.99
        if a.steady_site:ready=ready and m['site_settled']
        n=n+1 if ready else 0
        if monotonic()-note>15:
            status(a,'warming',progress=m.get('google_progress'),meshes=m.get('google_meshes'),ready_frames=n)
            note=monotonic()
        if n>=8 and monotonic()-start>1.5:return f
    raise TimeoutError('no stable frame')
def metric(rows,pre,post):
    arr=np.array(rows)
    caps,pubs,reads,sim,serial,game=arr.T
    span=reads[-1]-reads[0]
    gaps=np.diff(reads)
    return dict(n=len(rows),seconds=span,delivery_fps=(len(rows)-1)/span,producer_fps=(serial[-1]-serial[0])/(caps[-1]-caps[0]),
        wall_speed=(sim[-1]-sim[0])/(caps[-1]-caps[0]),p95_gap_ms=float(np.percentile(gaps,95)*1000),max_gap_ms=float(gaps.max()*1e3),
        p50_age_ms=float(np.median(reads-caps)*1000),p95_age_ms=float(np.percentile(reads-caps,95)*1000),
        p50_readback_ms=float(np.median(pubs-caps)*1000),skipped=int(serial[-1]-serial[0]+1-len(rows)),
        gpu_skips=post['gpu_skips']-pre['gpu_skips'],render_ticks_hz=(game[-1]-game[0])/(caps[-1]-caps[0]))
def measure(a,sub,folder,seconds,writer=None,lead=.45):
    folder.mkdir(parents=True,exist_ok=True)
    pre=sub.stats();data=[];mode=[];offsets=[]
    warm=None;last=None;first=None
    stepped=getattr(a,'diamond_step',False)
    single_eye=stepped and a.active==1 and a.film_eye==0 and a.compact
    while monotonic()<a.end:
        f=sub.read(20,first_eye_only=True) if single_eye else sub.read(20)
        m=f.meta
        if m['rejected']:raise ValueError('rejected command')
        if m['rate']!=1 or not m['settled']:continue
        if a.temporal>1 and (m.get('shutter_scope')!='fleet' or m['shutter_samples']!=a.temporal or abs(m['shutter_ms']-a.shutter_ms)>1e-5):
            raise ValueError('unexpected live exposure')
        if a.hybrid and not m.get('hybrid_ready'):raise ValueError('city changed during live test')
        if stepped:
            if m.get('step_hz')!=30:raise ValueError('expected stepped optical replay')
            if getattr(a,'window_uhd',False) and (f.row_offset!=840 or m['cameras']['cam0'].get('height')!=2160):
                raise ValueError('expected centered UHD aperture')
            if m['time_s']<a.step_origin-1e-5:continue
            if not data and m['time_s']-a.step_origin>.11:raise ValueError('missed start of stepped replay')
            if data and m['time_s']<=data[-1][3]:raise ValueError('non-increasing replay time')
        else:
            if warm is None:warm=f.captured
            if f.captured-warm<lead:continue
        if first is None:first=f
        data.append([f.captured,f.published,f.received,m['time_s'],f.serial,m['frame']])
        if a.parallax:mode.append(int(m['fleet_reprojected']))
        if a.steady_site and not (m['site_settled'] and m['hybrid_ready'] and m['map_credits']):
            raise ValueError('site changed during fixed-scene playback')
        if a.shoulder and abs(m['sensor_shoulder']-a.shoulder)>1e-5:raise ValueError('response curve mismatch')
        if getattr(a,'disk_ev',0) and abs(m['disk_ev']-a.disk_ev)>1e-6:raise ValueError('solar radiance mismatch')
        if getattr(a,'veil',0) and abs(m['veil_fraction']-a.veil)>1e-6:raise ValueError('lens scatter mismatch')
        if a.inset and abs(m['inset_detail']-a.inset)>1e-5:raise ValueError('inset material mismatch')
        if getattr(a,'fan_finish',False) and m.get('dark_fan_sections',0)<2:
            raise ValueError('missing rotor material override')
        if m.get('diamond_paint')!=getattr(a,'diamond_paint',None):
            raise ValueError('Diamond material override not confirmed')
        if getattr(a,'solar',False) and not m.get('solar_airframe'):raise ValueError('solar mode not confirmed')
        if getattr(a,'integrated_sun',False) and any(m['cameras'][f'cam{i}'].get('solar_mode')!=2 for i in range(a.active)):
            raise ValueError('solar integration not confirmed by all active cameras')
        if a.fleet_cube and m['fleet_cube']!=a.fleet_cube:raise ValueError('fleet cube resolution mismatch')
        if a.sample_sync and m['sample_sync']!=a.sample_sync:raise ValueError('sample sync mismatch')
        if a.readout_ms and abs(m['fleet_readout_ms']-a.readout_ms)>1.e-5:raise ValueError('readout mismatch')
        if a.drift:offsets.append((m['cloud_shift_east'],m['cloud_shift_north']))
        if a.diffuse and 'cloud_diffusion' not in m['weather']:raise ValueError('cloud light control not reported')
        if getattr(a,'cloud_study',0) and m['weather']['clouds'].get('study')!=a.cloud_study:raise ValueError('volume study not active')
        if a.fabric and m['weather'].get('wind_indicators')!=4:raise ValueError('missing live wind indicators')
        if a.lamps and not m['weather'].get('aircraft_lamps'):raise ValueError('missing aircraft light setting')
        if a.drop_ms and abs(m['weather']['particle_exposure_ms']-a.drop_ms)>1.e-5:raise ValueError('particle exposure mismatch')
        if writer:writer(f)
        last=f
        elapsed=m['time_s']-data[0][3] if stepped else f.captured-data[0][0]
        if elapsed>=seconds-(1e-6 if stepped else 0.):break
    post=sub.stats()
    if len(data)<3 or elapsed<seconds*.95:raise TimeoutError('trial incomplete')
    stats=metric(data,pre,post)
    if single_eye:stats['first_eye_only']=True
    if offsets:
        np.savetxt(folder/'cloud_shift.csv',np.column_stack((np.asarray(data)[:,0],offsets)),fmt='%.9f',delimiter=',',header='capture,east,north',comments='')
        if np.linalg.norm(np.subtract(offsets[-1],offsets[0]))<.003:raise ValueError('no sustained cloud motion')
    if mode:
        np.savetxt(folder/'fleet_mode.csv',np.column_stack((np.asarray(data)[:,4],mode)),fmt='%d',delimiter=',',header='serial,reprojected',comments='')
        save_json(folder/'fleet_mode.json',dict(n=len(mode),enabled=sum(mode),transitions=int(np.count_nonzero(np.diff(mode)))))
    np.savetxt(folder/'timestamps.csv',data,fmt='%.8f',delimiter=',',header='capture,publish,receive,scene_s,serial,ue_frame',comments='')
    e=a.edge
    for label,z in [('Start',first),('End',last)]:
        snap(folder/(label+'.png'),credited(z.bgr[:e,:e],z.meta))
        if a.program in ('passage','departure','landing') and a.active==2:
            from rooftop_trials import get_eye
            snap(folder/(label+'Context.png'),credited(get_eye(z,1),z.meta))
    save_json(folder/'trial.json',dict(stats=stats,actor=a.subject,edge=a.edge,cube=a.cube,hz=a.hz,grid=a.grid,planar=a.planar,
        shutter_ms=first.meta['shutter_ms'],shutter_samples=first.meta['shutter_samples'],
        fleet_readout_ms=first.meta.get('fleet_readout_ms',0.),
        shoulder=first.meta.get('sensor_shoulder',0.),
        disk_ev=first.meta.get('disk_ev',0.),
        veil=first.meta.get('veil_fraction',0.),
        dark_fan_sections=first.meta.get('dark_fan_sections',0),
        diamond_paint=first.meta.get('diamond_paint'),
        step_hz=first.meta.get('step_hz'),
        inset=first.meta.get('inset_detail',0.),sample_sync=first.meta.get('sample_sync',0),
        solar=first.meta.get('solar_airframe',False),
        integrated_sun_requested=getattr(a,'integrated_sun',False),
        fleet_cube=first.meta.get('fleet_cube',a.cube),
        steady_site=first.meta.get('site_settled',False),
        weather=first.meta['weather'],precipitation=first.meta.get('precipitation'),
        lenses=first.meta['cameras'],maps=attribution(first.meta),progress=first.meta.get('google_progress')))
    return stats
def capture(sub,a):
    # Ordered mode drains both slots when consecutive frames publish together.
    # Leave the default live monitor on its freshest-frame policy.
    if a.ordered:sub.latest=False
    bridge.limits['fov']=(4,240)
    if a.program!='baseline':
        import rooftop_trials
        return rooftop_trials.run(sub,a)
    summary={}
    for label,r in [('rig',.12),('shared',0),('repeat',.12)]:
        status(a,'setup',case=label)
        t,stamp=setup(a,'B739',r)
        f=wait_ready(a,sub,t,stamp)
        snap(a.out/(label+'.png'),credited(f.bgr,f.meta))
        replay(t-a.duration*.55,1)
        summary[label]=measure(a,sub,a.out/label,a.duration)
        save_json(a.out/'bench.json',summary)
        status(a,'measured',case=label,fps=summary[label]['delivery_fps'])
def parse_trial(args=None):
    p=argparse.ArgumentParser()
    p.add_argument('tag')
    p.add_argument('--program',default='baseline')
    p.add_argument('--runway-actor',choices=('B739','A320neo','DA42','C172P','DA62'))
    p.add_argument('--preview-test',type=int,nargs=2,metavar=('HZ','MS'))
    p.add_argument('--preview-reserve',type=int,metavar='MS')
    p.add_argument('--offline',action='store_true')
    p.add_argument('--planar',action='store_true')
    p.add_argument('--active',choices=range(1,7),type=int,default=6)
    p.add_argument('--plates',choices=range(1,7),type=int)
    p.add_argument('--low-lag',action='store_true')
    p.add_argument('--detail',action='store_true')
    p.add_argument('--finish',action='store_true')
    p.add_argument('--crown',action='store_true')
    p.add_argument('--contact',action='store_true')
    p.add_argument('--dense',action='store_true')
    p.add_argument('--horizon',action='store_true')
    p.add_argument('--leaf',type=int,choices=range(4),default=0)
    p.add_argument('--copse',action='store_true')
    p.add_argument('--compact',action='store_true')
    p.add_argument('--ordered',action='store_true')
    p.add_argument('--transport-only',action='store_true',help='time stepped readback without encoding video')
    p.add_argument('--window-uhd',action='store_true',help='transfer only the centered 3840 x 2160 aperture')
    p.add_argument('--fill',type=float)
    p.add_argument('--compensation',type=float,default=0.,help='Positive stops increase exposure')
    p.add_argument('--meadow',action='store_true')
    p.add_argument('--roof',action='store_true')
    p.add_argument('--sheds',action='store_true')
    p.add_argument('--cables',action='store_true')
    p.add_argument('--parallax',action='store_true')
    p.add_argument('--drift',action='store_true')
    p.add_argument('--boughs',action='store_true')
    p.add_argument('--woodline',action='store_true')
    p.add_argument('--mown',action='store_true')
    p.add_argument('--prime',action='store_true')
    p.add_argument('--parallel-film',action='store_true')
    p.add_argument('--film-eye',type=int,choices=range(6))
    p.add_argument('--atlas-film',action='store_true')
    p.add_argument('--rgb-copy',action='store_true')
    p.add_argument('--shoulder',type=float,default=0.)
    p.add_argument('--disk-ev',type=float,default=0.)
    p.add_argument('--veil',type=float,default=0.)
    p.add_argument('--lot',action='store_true')
    p.add_argument('--patina',action='store_true')
    p.add_argument('--aisle',type=int,choices=(0,1,2),default=0)
    p.add_argument('--steady-site',action='store_true')
    p.add_argument('--fabric',action='store_true')
    p.add_argument('--lamps',action='store_true')
    p.add_argument('--park',action='store_true')
    p.add_argument('--supports',action='store_true')
    p.add_argument('--east-mps',type=float)
    p.add_argument('--north-mps',type=float)
    p.add_argument('--diffuse',action='store_true')
    p.add_argument('--drop-ms',type=float,default=0.)
    p.add_argument('--rain',type=float)
    p.add_argument('--cloud-cover',type=float)
    p.add_argument('--cloud-density',type=float)
    p.add_argument('--cloud-study',type=int,choices=range(8),default=0)
    p.add_argument('--fleet-aa',action='store_true')
    p.add_argument('--terminal',action='store_true')
    p.add_argument('--solar',action='store_true')
    p.add_argument('--fan-finish',action='store_true')
    p.add_argument('--diamond-paint',choices=('white','blue','red'))
    p.add_argument('--diamond-step',action='store_true')
    p.add_argument('--integrated-sun',action='store_true')
    p.add_argument('--fleet-cube',type=int,default=0)
    p.add_argument('--shutter-ms',type=float,default=0.)
    p.add_argument('--temporal',type=int,choices=[1,3,5],default=1)
    p.add_argument('--sample-sync',type=int,choices=[0,1,2],default=0)
    p.add_argument('--readout-ms',type=float,default=0.)
    p.add_argument('--inset',type=float,default=0.)
    p.add_argument('--ridge',type=int,choices=range(13),default=0)
    p.add_argument('--depth-check',action='store_true')
    p.add_argument('--wet',type=float,default=0.)
    p.add_argument('--shimmer',type=float,default=0.)
    p.add_argument('--tilt',type=float,default=18.)
    p.add_argument('--model',type=int,choices=range(4),default=0)
    p.add_argument('--ratio',type=float,default=1.)
    p.add_argument('--fit',type=int,choices=range(3),default=1)
    for k,d in [('edge',1024),('cube',1280),('grid',2),('hz',60),('cap',60),('seconds',840),('city_error',16)]:
        p.add_argument('--'+k.replace('_','-'),type=int,default=d)
    for k,d in [('hour',20.5),('fog',.0036),('field',135.),('duration',9.)]:
        p.add_argument('--'+k,type=float,default=d)
    for k,d in [('psf',.35),('rim',.76),('falloff',.63),('fringe',.3),('electrons',0.),('read',2.3)]:
        p.add_argument('--'+k,type=float,default=d)
    p.add_argument('--preset',default='scattered',choices=w.presets)
    a=p.parse_args(args)
    if a.solar and not a.contact:raise ValueError('airframe shadow requires contact lighting')
    if a.integrated_sun and (not a.solar or a.active>2 or not a.detail):
        raise ValueError('integrated sunlight requires direct solar shadows')
    if a.preview_reserve is not None and (not a.preview_test or not 0<a.preview_reserve<a.preview_test[1]):
        raise ValueError('reserve trial needs a positive delay below the baseline')
    if a.preview_test:
        hz,ms=a.preview_test
        if a.offline or a.program not in ('latency','rigbench') or not 12<=hz<=60 or not 1<=ms<=180:
            raise ValueError('preview timing requires hybrid latency or rigbench, 12–60 Hz and 1–180 ms')
    arc=a.program in ('departure','landing')
    # UHD may be captured slower than wall time while retaining the same 30 Hz scene clock.
    caps=(10,15,30) if a.edge==3840 else (30,)
    if a.diamond_step and not (a.offline and arc and a.active==1 and a.runway_actor in ('DA42','DA62')
                               and a.film_eye==0 and a.ordered and a.cap in caps):
        raise ValueError('stepped capture requires an ordered local single-eye Diamond pass with a supported cap')
    if a.transport_only and (not a.diamond_step or not a.compact or a.rgb_copy):
        raise ValueError('transport measurement requires a compact stepped capture without extra video')
    if a.diamond_paint and not (a.offline and arc):
        raise ValueError('Diamond material controls require a local runway capture')
    if arc and (a.duration!=18 or a.active not in (1,2) or not a.detail or a.edge%32):
        raise ValueError('runway passes need 18 seconds and one or two detail views at a multiple of 32 pixels')
    if a.runway_actor and not (arc or a.program=='passage'):raise ValueError('runway actor requires departure, landing or passage')
    if a.atlas_film and (a.program!='rigfilm' or a.active!=6 or a.film_eye is not None or
                         a.edge>1024 or a.edge%16 or not a.parallel_film or not a.prime):
        raise ValueError('native array film requires all six cameras, parallel primed encoding and aligned edges up to 1024')
    if a.rgb_copy and (a.film_eye is None or a.duration>18 or a.edge>1280):
        raise ValueError('RGB recording requires one selected eye at up to 1280 px and 18 seconds')
    if a.film_eye is not None and (a.film_eye>=a.active or a.edge%2 or not (arc or a.program=='rigfilm' and a.active==6)):
        raise ValueError('single-eye export needs an active runway or ring camera with an even width')
    if a.sample_sync and a.temporal==1:raise ValueError('synchronization requires multiple time samples')
    if a.readout_ms and (a.temporal!=5 or not abs(a.readout_ms)<=2*a.shutter_ms/3):
        raise ValueError('signed fleet readout needs 5 samples with |readout| <= 2/3 of the exposure')
    if a.terminal and (not a.boughs or a.lot):
        raise ValueError('terminal foliage requires a bough manifest without the parking experiment')
    if a.fleet_cube and (a.parallax or not 512<=a.fleet_cube<=a.cube or a.field<=145 or a.active!=6 or
                        a.program not in ('rigfilm','rigbench') or a.offline or a.model==1):
        raise ValueError('independent wide cameras need a fleet cube from 512 up to the background size')
    if not 0<=a.inset<=1.5 or a.inset and (a.offline or a.parallax or not a.copse):
        raise ValueError('inset detail needs the local hybrid inset and independent depth, strength 0 to 1.5')
    if not 0<=a.shoulder<=1:raise ValueError('response curve blend must be in [0,1]')
    if not 0<=a.disk_ev<=8:raise ValueError('solar radiance sweep out of range')
    if not 0<=a.veil<=.025:raise ValueError('lens scatter fraction out of range')
    if a.steady_site and a.offline:raise ValueError('fixed site requires a hybrid view')
    if a.fabric and a.parallax:raise ValueError('wind indicators require independent live cameras')
    if a.cloud_cover is not None and not 0<=a.cloud_cover<=1:raise ValueError('invalid cloud coverage')
    if a.cloud_density is not None and not .01<=a.cloud_density<=3:raise ValueError('invalid cloud density')
    if a.lamps and a.parallax:raise ValueError('lamps need depth from each independent sensor')
    if a.park and not a.sheds:raise ValueError('park metal variant requires --sheds')
    if a.lot and (not a.copse or a.offline):raise ValueError('parking coating requires the hybrid copse layer')
    if a.patina and (a.lot or a.aisle or a.meadow or not all((
            a.terminal,a.park,a.fabric,a.mown,a.woodline,a.boughs,a.sheds,a.cables,a.roof,a.copse))):
        raise ValueError('roof comparison requires the terminal and complete park site')
    if a.aisle and (a.lot or a.meadow or a.terminal or a.cube>1536 or not all((
            a.park,a.fabric,a.mown,a.woodline,a.boughs,a.sheds,a.cables,a.roof,a.copse))):
        raise ValueError('aisle test uses the hybrid parking, foliage, cable and metal roof combination')
    if a.supports and (a.offline or a.parallax):raise ValueError('thin supports require a hybrid scene with independent depth')
    if any(m is not None and not -30<=m<=30 for m in (a.east_mps,a.north_mps)):
        raise ValueError('wind components must be within ±30 m/s')
    if a.rain is not None and (a.preset not in ('rain','storm') or not 0<=a.rain<=1):
        raise ValueError('rain overrides require rain or storm with a level from 0 to 1')
    if not 0<=a.drop_ms<=6 or (a.drop_ms>0 and a.preset not in ('rain','storm','snow')):
        raise ValueError('particle exposure is 0 to 6 ms during precipitation')
    if (a.temporal==1)!=(a.shutter_ms==0) or not 0<=a.shutter_ms<=12:
        raise ValueError('use three or five time samples for a shutter between 0 and 12 ms')
    if a.program=='passage' and (a.active>2 or a.duration!=6):
        raise ValueError('passage angles require one or two cameras at 6 m and a 6 s exposure sequence')
    if a.temporal>1 and (not a.detail or a.active>2 or a.preset in ('rain','storm','snow') or a.program not in ('shutter','surface','regional','outbound','passage','close','departure','landing')):
        raise ValueError('live exposure requires a dry direct camera and replay')
    if a.ridge and (a.offline or not a.detail or a.horizon or a.active>2 or a.cube>1280):
        raise ValueError('focused city streaming requires up to two hybrid detail cameras at cube <= 1280, without horizon hints')
    # The UHD timing probe can measure one ray per native pixel while retaining
    # the same 4480-wide aircraft texture. Keep scored video at its normal grid.
    probe_ray=a.window_uhd and a.transport_only and a.edge==3840 and a.grid==1
    if a.fleet_aa and (not a.dense or not a.detail or a.active>2 or (a.grid<2 and not probe_ray)):
        raise ValueError('fleet supersampling requires --dense --detail, up to two eyes and grid >= 2')
    if a.drift and (a.program not in ('rigfilm','rigbench','passage','surface','departure','landing') or a.parallax or a.preset=='clear' or a.model==1 or not a.detail):
        raise ValueError('cloud motion needs independent cached views in a cloudy rigfilm, passage or surface trial')
    if a.depth_check and (a.program!='rigfilm' or a.preset!='clear' or a.electrons or a.shimmer):
        raise ValueError('controlled still pairs require a clear fixed rigfilm with noise and shimmer off')
    if a.parallax and (a.active!=6 or a.program not in ('rigbench','rigfilm') or a.cables or a.wet or a.preset in ('rain','storm','snow')):
        raise ValueError('the experimental fleet depth pass needs six dry ring cameras')
    assert a.tag.replace('-','').replace('_','').isalnum()
    if not ((a.wet==-1 or 0<=a.wet<=1) and 0<=a.shimmer<=140):
        raise ValueError('wet must be -1 for rain or in [0,1], shimmer must be in [0,140] microradians')
    if not -2<=a.compensation<=2 or (a.fill is not None and not 0<=a.fill<=3):
        raise ValueError('exposure compensation outside ±2 or sky factor outside 0 to 3')
    if not a.offline and a.city_error<16:raise ValueError('Limit city detail to the verified streaming budget')
    if a.window_uhd and a.edge!=3840:
        raise ValueError('window transfer requires UHD')
    if a.edge==3840:
        if not (a.diamond_step and a.compact and a.dense and a.fleet_aa and a.cube==1120
                and (a.plates or a.active)==1 and a.temporal==1 and a.parallel_film and a.prime):
            raise ValueError('UHD requires one compact stepped Diamond view, cube 1120, dense fleet AA and primed parallel film')
    elif not 256<=a.edge<=1536 and not (a.edge==1920 and a.active==1 and a.compact and a.film_eye==0 and a.detail):
        raise ValueError('Full HD requires one compact detail view and film eye 0')
    assert 256<=a.cube<=1536 and 1<=a.grid<=4 and 1<=a.hz<=90 and 1<=a.cap<=120
    return a
def run_trial(arguments, *, scheduled=True):
    a=parse_trial(arguments)
    if scheduled:
        a.seconds=min(a.seconds,int(STOP-time()-60))
        if a.seconds<60:raise TimeoutError('end of overnight window')
    elif not 60<=a.seconds<=900:
        raise ValueError('manual trial requires a 60 to 900 second limit')
    a.out=BASE/a.tag
    a.out.mkdir(exist_ok=False,parents=True)
    save_json(a.out/'request.json',dict(arguments=arguments,utc=now(),edge=a.edge,cube=a.cube,
        grid=a.grid,active=a.active,cap=a.cap,hz=a.hz,finish=a.finish,detail=a.detail,low_lag=a.low_lag,offline=a.offline,program=a.program))
    a.hybrid=not a.offline
    a.light_check=False;a.radius=.12;a.mast=6.;a.start=470;a.mode='trials';a.subject='B739'
    a.end=monotonic()+a.seconds-12
    cv2.setNumThreads(3)
    status(a,'starting',args=arguments)
    try:
        w.run(a,sys.modules[__name__])
        status(a,'complete')
    except Exception as exc:
        status(a,'failed',reason=type(exc).__name__)
        raise
def main():
    run_trial(sys.argv[1:])

if __name__=='__main__':main()
