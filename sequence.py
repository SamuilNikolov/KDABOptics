"""Bounded and repeatable six-sensor research capture from the standalone game."""
import time,subprocess,shutil,argparse,re
from flight import Fleet,ROOT,read_json,save_json,np,enu
from PIL import Image,ImageDraw
dest=ROOT/'Sim/Saved/Optics/Sequence'
def locations(study=None):
    if study is None:return ROOT/'Data/sequence.json',dest,ROOT/'Results'
    if not re.fullmatch('[a-z][a-z0-9_]{0,23}',study):raise ValueError('invalid study identifier')
    return ROOT/f'Data/Studies/{study}.json',dest.with_name('Sequence_'+study),ROOT/'Results/Studies'/study
def exposure(shutter_ms=0,samples=1,electrons=0,read_e=0,seed=0):
    return dict(shutter_ms=shutter_ms,samples=samples,electrons=electrons,read_e=read_e,seed=seed)
def validate_exposures(times,edge,rows):
    from bridge import validate as check
    if len(rows)!=len(times):raise ValueError('one exposure per delivered frame required')
    count=0
    for t,r in zip(times,rows):
        if type(r) is not dict or set(r)!=set(exposure()):raise ValueError('invalid exposure schema')
        check('noise','cam0',dict(t=t,**{k:r[k] for k in ('electrons','read_e','seed')}))
        n=r['samples'];d=r['shutter_ms']
        if type(n) is not int or n not in range(1,16,2) or type(d) not in (int,float) or not 0<=d<=100:
            raise ValueError('odd temporal sample count 1..15 and shutter width 0..100 ms required')
        if (d==0)!=(n==1) or not d*.0005<=t<=1e8-d*.0005:raise ValueError('invalid shutter interval')
        count+=n
    if count>640 or 6*count*edge*edge>1500000000:raise ValueError('temporal render budget exceeded')
    return count
def frames(study=None):
    config,folder,_=locations(study)
    job=read_json(config)
    for index,t in enumerate(job['times']):
        meta=read_json(folder/f'{index:04d}.json')
        if 'weather' in job:
            assert all(np.isclose(meta['weather'][k],value,rtol=1e-5,atol=1e-6) for k,value in job['weather'].items())
        if 'clouds' in job:
            assert meta['weather']['clouds']==job['clouds']
        assert job['edge']==meta['edge'] and job['cube']==meta['cube']
        assert job.get('grid',1)==meta.get('grid',1)
        if 'exposures' in job:
            row=job['exposures'][index]
            assert meta['shutter_samples']==row['samples'] and meta['shutter_ms']==row['shutter_ms']
            for camera in meta['cameras'].values():
                assert camera['noise_key']==row['seed']
                assert all(np.isclose(camera[k],row[k],rtol=1e-6) for k in ('electrons','read_e'))
        assert meta['frame']==index and abs(meta['time_s']-t)<1.e-7 and meta['loaded_percent']>=99.99
        yield meta,folder/f'{index:04d}.png'
def validate(study=None):
    config,folder,out=locations(study)
    f=Fleet()
    archived='moving_sections' not in next(iter(next(frames(study))[0]['aircraft'].values()))
    if archived:
        # Old captures predate the dual-wheel support correction. Keep the
        # independent comparison against the trajectories actually used.
        data=ROOT/'Data/Archive/ground_v1.npz'
        if not data.exists():raise RuntimeError('run python archive_pose.py first')
        with np.load(data,allow_pickle=False) as prior:
            f.tracks={k:prior[k] for k in f.info}
    errors=[];attitudes=[];bounds=[];cameraerrors=[]
    times=read_json(config)['times']
    cols=min(4,len(times));rows=(min(12,len(times))+cols-1)//cols
    samples=set(np.linspace(0,len(times)-1,min(12,len(times))).round().astype(int))
    sheet=Image.new('RGB',(cols*375,rows*275),(16,20,27))
    draw=ImageDraw.Draw(sheet)
    n=0
    for meta,path in frames(study):
        t=meta['time_s']
        truth=f.at(t)
        assert set(meta['aircraft'])==set(truth)
        for name,target in truth.items():
            actual=meta['aircraft'][name]
            if not archived:
                from airframe_pose import animation
                spec=f.info[name]
                ref=animation(name,spec,t+spec['offset'])
                assert actual['moving_sections']==(1 if name=='C172P' else 5)
                assert actual['animation_source']=='circuit'
                assert abs(actual['gear']-ref['gear'])<1.e-6 and abs(actual['rpm']-ref['rpm'])<1.e-6
                assert abs((actual['shaft_deg']-ref['shaft_deg']+180)%360-180)<.001
            errors.append(np.linalg.norm(target[:3]-actual['enu']))
            errors.append(np.linalg.norm(target[:3]-enu(*actual['llh'])))
            attitudes.append(abs((target[3:]-actual['heading_pitch_roll']+180)%360-180).max())
        spec=read_json('Results/assembly.json')
        for index,cam in enumerate(spec['cameras']):
            c=meta['cameras'][cam['id']]
            cameraerrors.append(np.linalg.norm(np.array(c['forward'])*[1,-1,1]-cam['forward']))
            assert np.linalg.norm(np.array(c['enu'])*[100,-100,100]-cam['loc'])<.01
        with Image.open(path) as source:
            assert source.size==(meta['edge']*3,meta['edge']*2)
            if meta['frame'] in samples:
                im=source.convert('RGB').resize((375,250),Image.Resampling.LANCZOS)
                pos=(375*(n%cols),275*(n//cols))
                bounds.append(np.std(np.asarray(im)))
                sheet.paste(im,pos);draw.text((pos[0]+6,pos[1]+254),f"frame {meta['frame']:03d}    {t:.3f} s",fill='white')
                n+=1
    if study:
        with Image.open(folder/'Background.png') as clean:
            assert clean.size==(meta['edge']*3,meta['edge']*2)
            assert np.std(np.asarray(clean.resize((300,200))).astype(float)[:,:,:3])>12
    sheet.save(out/'Sequence.png')
    stats=dict(frames=len(times),start=times[0],end=times[-1],max_position_error_m=max(errors),
               max_attitude_error_deg=max(attitudes),max_camera_direction_error=max(cameraerrors),
               minimum_thumbnail_std=float(min(bounds)))
    print(stats)
    assert max(errors)<.0001 and max(attitudes)<.005 and max(cameraerrors)<1e-5 and min(bounds)>12
    save_json(out/'sequence_check.json',stats)
def record(times,edge,cube,study=None,clips=None,weather=None,grid=1,exposures=None,clouds=None):
    assert grid in (1,2,3,4)
    assert 0<len(times)<=192 and 256<=edge<=2048 and 256<=cube<=2048
    assert 6*len(times)*edge*edge<=400_000_000 and all(0<=t<=1e8 for t in times)
    assert shutil.disk_usage(ROOT).free>6_000_000_000
    config,folder,out=locations(study)
    if study:
        config.parent.mkdir(parents=True,exist_ok=True)
        out.mkdir(parents=True,exist_ok=True)
        if study=='sky_clouds' and (not clouds or len(times)>32 or edge>1024):
            raise ValueError('sky_clouds is reserved for at most 32 cloud frames through 1024 px')
        if not config.exists() and study!='sky_clouds' and len(list(config.parent.glob('*.json')))>=12:
            raise ValueError('study limit reached, reuse an existing study identifier')
    options=dict(times=times,edge=edge,cube=cube,grid=grid,clips=clips or [])
    if exposures is not None:
        if not study:raise ValueError('name a study to vary shutter or noise')
        validate_exposures(times,edge,exposures)
        options['exposures']=exposures
    if weather:
        from bridge import validate as validate_input
        validate_input('weather','site',weather)
        options['weather']=weather
    if clouds:
        from bridge import validate as validate_input
        validate_input('clouds','site',clouds)
        options['clouds']=clouds
    save_json(config,options)
    exe='C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
    cmd=[exe,str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash','-nop4',
         '-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsSequence',f'-OpticsCube={cube}',f'-OpticsEdge={edge}']
    if study:cmd.append('-OpticsStudy='+study)
    cmd.append(f'-OpticsGrid={grid}')
    log=out/'sequence.log'
    start=time.monotonic()
    with log.open('wb') as stream:
        job=subprocess.run(cmd,stdout=stream,stderr=subprocess.STDOUT,timeout=330)
    print('Sequence exit',job.returncode,'elapsed',time.monotonic()-start)
    events=log.read_text(errors='replace')
    if job.returncode!=0 or f'Optics sequence complete {len(times)}' not in events:
        raise RuntimeError('\n'.join(x for x in events.splitlines() if 'Error:' in x or 'Optics ' in x)[-1500:])
    validate(study)
def passes(study,ids,frames_per_clip=20,edge=1024,cube=1536,hz=12,weather=None,grid=1):
    f=Fleet()
    eye=enu(*read_json('Data/scene.json')['mount'])
    cfg=read_json('Data/circuits.json')
    times=[];clips=[]
    for key in ids:
        samples=f.tracks[key]
        nearest=np.linalg.norm(samples[:,:3]-eye,axis=1).argmin()
        center=(nearest/cfg['hz']-f.info[key]['offset'])%f.info[key]['period']
        first=len(times)
        start=center-(frames_per_clip//2+(2 if frames_per_clip>8 else 0))/hz
        times.extend([start+i/hz for i in range(frames_per_clip)])
        clips.append(dict(first=first,frames=frames_per_clip,hz=hz,subject=key,center_s=center))
    record(times,edge,cube,study,clips,weather,grid)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--start',type=float,default=8.25)
    parser.add_argument('--fps',type=float,default=12.)
    parser.add_argument('--frames',type=int,default=48)
    parser.add_argument('--edge',type=int,default=1024)
    parser.add_argument('--cube',type=int,default=1280)
    parser.add_argument('--grid',type=int,choices=[1,2,3,4],default=1)
    parser.add_argument('--validate',action='store_true')
    parser.add_argument('--study')
    parser.add_argument('--shutter-ms',type=float,default=0.)
    parser.add_argument('--samples',type=int,default=1)
    parser.add_argument('--electrons',type=float,default=0.)
    parser.add_argument('--read-e',type=float,default=0.)
    parser.add_argument('--seed',type=int,default=0)
    presets=read_json('Data/daylight.json')
    layers=read_json('Data/clouds.json')
    parser.add_argument('--clouds',choices=list(layers))
    parser.add_argument('--weather',choices=list(presets))
    parser.add_argument('--passes',choices=['light','jets','fine'])
    args=parser.parse_args()
    if args.clouds and (args.passes or args.validate or not args.study):
        parser.error('cloud presets need a named single-clip study')
    response=exposure(args.shutter_ms,args.samples,args.electrons,args.read_e,args.seed)
    if response!=exposure() and (args.validate or args.passes or not args.study):
        parser.error('use a named --study with --start and --frames to change shutter or noise')
    weather=presets.get(args.weather)
    if weather and not args.study:parser.error('use a named study for daylight variants')
    if args.validate:validate(args.study)
    elif args.passes:
        if not args.study:parser.error('--passes requires --study')
        if args.passes=='fine':
            passes(args.study,['C172P','DA62','DA42','A320neo','B739'],3,2048,2048,args.fps,weather,args.grid)
        else:
            keys=['C172P','DA62','DA42'] if args.passes=='light' else ['A320neo','B739']
            passes(args.study,keys,20,args.edge,args.cube,args.fps,weather,args.grid)
    else:
        assert 0<args.frames<=192 and 0<args.fps<=240
        rows=None if response==exposure() else [dict(response,seed=args.seed+i) for i in range(args.frames)]
        if args.shutter_ms>1000/args.fps:parser.error('overlapping shutter intervals')
        record([args.start+i/args.fps for i in range(args.frames)],args.edge,args.cube,args.study,weather=weather,grid=args.grid,exposures=rows,clouds=layers.get(args.clouds))
