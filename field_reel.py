"""Assemble chaptered real-time review reels without resampling source footage."""
from night_report import ROOT,OUT,export,read,write,inspect
import subprocess,json,sys
def combine(name,segments):
    text=[';FFMETADATA1','title=KDAB / MicaPlex / '+name,'comment=Simulated rooftop camera output. Capture timings in accompanying CSV.']
    files=[]
    matrix=[]
    total=0
    size=None
    for title,run,shot in segments:
        assert not set(title)&set('=;#\\\n')
        p=ROOT/run/shot
        v=read(p/'film.json');r=read(p/'trial.json');stats=r['stats']
        assert read(p.parent/'state.json')['stage']=='complete'
        assert v['output_fps']==30 and len(v['serials'])==v['frames']
        assert size in (None,v['size']) and (p/'Live.mp4').exists()
        assert abs(stats['wall_speed']-1.)<.02
        size=v['size']
        caption=f'{title}   /   {stats["delivery_fps"]:.1f} fps delivered'
        files.append(f"file '../{run}/{shot}/Live.mp4'")
        text.extend(['[CHAPTER]','TIMEBASE=1/30',f'START={total}',f'END={total+v["frames"]}',f'title={caption}'])
        w=r['weather'];precip=r['precipitation']
        options=read(p.parent/'request.json',{}).get('arguments',[])
        matrix.append(dict(title=title,source=(p/'Live.mp4').relative_to(ROOT).as_posix(),start_s=round(total/30,4),
            frames=v['frames'],held=v['held_slots'],fps=round(stats['delivery_fps'],2),
            age95_ms=round(stats['p95_age_ms'],2),source_skips=stats['skipped'],gpu_skips=stats['gpu_skips'],
            wall_speed=round(stats['wall_speed'],4),sun_elevation_deg=round(w['sun_elevation'],2),
            cloud_input=round(w['clouds']['coverage'],2),fog=round(w['fog_density'],5),
            fill=round(w['sky_factor'],3),ev=round(r['lenses']['cam0']['ev'],3),
            falloff_ev=round(r['lenses']['cam0']['falloff_ev'],3),shoulder=r.get('shoulder',0.),
            veil=round(r.get('veil',0.),6),
            disk_ev=r.get('disk_ev',0.),cloud_study=w.get('clouds',{}).get('study',0),
            solar_mode=r['lenses']['cam0'].get('solar_mode',int(r.get('solar',False))),
            fan_finish='--fan-finish' in options,patina='--patina' in options,
            sensor_width=r['edge'],sensor_height=r['lenses']['cam0']['height'],
            sensor_field=r['lenses']['cam0']['fov'],sensor_model=r['lenses']['cam0']['projection'],
            aircraft_exposure_ms=r.get('shutter_ms',0.),aircraft_samples=r.get('shutter_samples',1),
            aircraft_readout_ms=r.get('fleet_readout_ms',0.),
            exposure_sync=r.get('sample_sync',0),inset=r.get('inset',0.),
            particle_ms=round(w.get('particle_exposure_ms',0),3),rain=round(precip['rain'],3),snow=round(precip['snow'],3)))
        total+=v['frames']
    target=OUT/(name+'.mp4')
    tmp=target.with_suffix('.building.mp4')
    chapters=target.with_suffix('.ffmeta')
    spec=target.with_suffix('.list')
    write(chapters,'\n'.join(text)+'\n')
    write(spec,'\n'.join(files)+'\n')
    subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-y','-f','concat','-safe','0','-i',str(spec),
        '-f','ffmetadata','-i',str(chapters),'-map','0:v','-c','copy','-map_metadata','1','-map_chapters','1',
        '-movflags','+faststart',str(tmp)],check=True)
    check=inspect(tmp,total,size)
    doc=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-of','json',str(tmp)]))
    assert len(doc['chapters'])==len(segments)
    for ch,m in zip(doc['chapters'],matrix):
        assert ch['tags']['title'].startswith(m['title'])
        assert abs(float(ch['start_time'])-m['start_s'])<.002
    tmp.replace(target)
    export(name+'_chapters.csv',matrix)
    print(name,total,size,check['duration'],'s',len(matrix),'verified chapters')
if __name__=='__main__':
    fleet=[('B739','737-900ER'),('A320neo','A320neo'),('DA42','DA42'),('C172P','C172P'),('DA62','DA62')]
    if 'scatter' in sys.argv:
        combine('LensScatter',[(f'Lens scatter {k:g}%','E4_wing'+str(i),'00_B739_ring')
            for i,k in enumerate([0,.1,.4,1.2])])
    if 'headroom' in sys.argv:
        combine('SolarResponse',[(label,f'E5_disk{i}','00_B739_ring') for i,label in enumerate(
            ['Reference','4 stops','4 stops + 1.2% wing','6 stops + 1.2% wing','8 stops + 1.2% wing'])])
    if 'atlas' in sys.argv:
        combine('SquareArray',[(label,f'R5_array{i}','00_B739_ring') for i,label in
            [(0,'190 degree equisolid'),(1,'145 degree equidistant'),(4,'210 degree circular'),(5,'180 degree stereographic')]])
    if 'rowtime' in sys.argv:
        combine('Readout',[(name+' / '+direction,f'I4_scan{i}',shot)
            for shot,name in [('00_B739_outbound','737-900ER'),('01_DA42_outbound','DA42'),('02_C172P_outbound','Cessna 172P')]
            for i,direction in [(2,'Global / 3 ms'),(0,'Top down / 2 ms scan'),(1,'Bottom up / 2 ms scan')]])
    if 'ceilingfog' in sys.argv:
        combine('OvercastRange',[(f'{name} / fog {fog} / +{ev} EV',f'X7_deck{i}',shot)
            for name,shot in [('737-900ER','00_B739_rotate'),('A320neo','01_A320neo_land')]
            for i,(fog,ev) in enumerate([(.016,.67),(.009,.67),(.006,.67),(.004,.67),(.006,1.33)])])
    if 'cumulus' in sys.argv:
        levels=[(0,'Standard sky'),(3,'Close cloud field'),(6,'Close with detail'),(7,'Intermediate with detail')]
        combine('Cumulus',[(name,('X8' if i>=6 else 'X6')+f'_volume{i}','00_B739_outbound') for i,name in levels])
        combine('CloudDome',[(name,f'X8_sky{i}','00_B739_ring') for i,name in levels])
    if 'volume' in sys.argv:
        chapters=[]
        for n in range(6):
            path=f'X6_volume{n}'
            shot='00_B739_outbound'
            c=read(ROOT/path/shot/'trial.json')['weather']['clouds']
            assert c['study']==n
            desc='Standard sampling' if not n else 'Higher sampling'
            chapters.append((desc+f" / noise x{c['noise_factor']:.2f} / layout x{c['layout_factor']:.2f}",path,shot))
        combine('CloudVolume',chapters)
    if 'skyflow' in sys.argv:
        combine('CloudDrift',[(title+' / '+label,f'X4_direct{k}',f'{i:02d}_{actor}_outbound')
                    for i,(actor,title) in enumerate(fleet) if actor in ('B739','DA42','DA62')
                    for k,label in enumerate(['Fixed sky','Wind 4 east 9 north m/s','Wind 4 west 9 south m/s'])])
    if 'dimlight' in sys.argv:
        for mode,shot,name in [('rigfilm','00_B739_ring','CloudExposure'),('foliage','00_B739_rotate','LowContrast')]:
            combine(name,[(f'Overcast / +{v} EV',f'X5_level{i}_{mode}',shot)
                for i,v in enumerate([0,.67,1.33])])
    if 'shadowlight' in sys.argv:
        combine('SunAngles',[(label+' / '+name,f'S5_sun3_{hour}',f'{i:02d}_{actor}_rotate')
            for i,(actor,name) in enumerate([fleet[0],fleet[1],fleet[2],fleet[4],fleet[3]])
            for label,hour in [('High sun',1500),('Low sun',2270)]])
    if 'showcase' in sys.argv:
        for title,tag,bodies in [('Rooftop','M6_roof_',fleet),('FineGate','M7_gate_',fleet[:2])]:
            clips=[]
            for actor,name in bodies:
                run=tag+actor
                if read(ROOT/run/'state.json',{}).get('stage')!='complete':continue
                req=read(ROOT/run/'request.json')
                kind=req['program']
                clips.append((name+' / '+kind.title(),run,f'00_{actor}_{kind}'))
            if clips:combine(title,clips)
    if 'clarity' in sys.argv:
        combine('Daylight',[(name+' / '+label,tag,f'00_{actor}_departure')
            for actor,name in [('B739','737-900ER'),('C172P','Cessna 172P')]
            for label,tag in [('Reference',f'N4_rgb_runway{actor}'),('Light haze',f'C5_vis0_{actor}'),('Low haze',f'C5_vis1_{actor}')]])
    if 'patina' in sys.argv:
        combine('ParkRoofs',[(f'{hour} UTC / '+name,f'Z5_park{i}_{stamp}','00_C172P_outbound')
            for stamp,hour in [(2050,'20h30'),(1450,'14h30')] for i,name in enumerate(['Original sheets','Aged panels'])])
    if 'pairrate' in sys.argv:
        combine('DualExposure',[(title+' / '+str(ms)+' ms',f'P4_pair768_3_{ms}_1',f'{i:02d}_{actor}_outbound')
            for i,(actor,title) in enumerate(fleet) for ms in (2,5)])
    if 'passage' in sys.argv:
        for name,setting,label in [('Passage','1024_1_5','5 ms'),('Context','1280_2_1','Instantaneous'),
                                   ('ContextShutter','768_2_5','5 ms')]:
            combine(name,[(title+' / '+label,'P3_full'+setting,f'{i:02d}_{actor}_outbound')
                          for i,(actor,title) in enumerate(fleet)])
    if 'fan' in sys.argv:
        combine('EngineLight',[(f'A320neo / {kind} / {material}',f'F5_fan{i}_{kind}',f'00_A320neo_{kind}')
            for kind in ('landing','departure') for i,material in enumerate(('Original fan','Matte blades'))])
    if 'aisle' in sys.argv:
        combine('ParkingLight',[(f'{hour/100:g} UTC / {material}',f'H5_strip{i}_{hour}','00_B739_ring')
            for hour in (2050,1450) for i,material in enumerate(('Original surface','Light wear','More wear'))])
    if 'arcs' in sys.argv:
        for kind,name in [('departure','Rotation'),('landing','Touchdown')]:
            combine(name,[(title+' / '+kind,'A4_'+kind+'1',f'{i:02d}_{actor}_{kind}')
                for i,(actor,title) in enumerate(fleet)])
        combine('RunwayPair',[(title+' / '+kind,'A4_'+kind+'2',f'{i:02d}_{actor}_{kind}')
            for i,(actor,title) in enumerate(fleet) for kind in ('departure','landing')])
    if 'conditions' in sys.argv:
        combine('Conditions',[(title+' / '+kind+' / '+weather,f'M4_{kind}_{actor}_{weather}',f'00_{actor}_{kind}')
            for (actor,title),(kind,weather) in zip(fleet,[('departure','clear'),('landing','scattered'),
                ('departure','rain'),('landing','haze'),('departure','overcast')],strict=True)])
    if 'site' in sys.argv:
        combine('Field',[(title+' / '+label,tag,'00_B739_rotate')
            for title,hour in [('15h UTC','1500'),('20h30 UTC','2050')]
            for tag,label in [('G3_grain0_'+hour,'Reference'),('G3_grain2_'+hour,'Field texture'),
                              ('Q3_sprout1_'+hour,'Finer foliage without field texture')]])
    if 'exposure' in sys.argv:
        combine('Exposure',[(title+' / '+label,'I3_boundary1_'+mode,actor+'_outbound')
            for actor,title in [('00_B739','737-900ER'),('01_DA42','DA42'),('02_C172P','C172P')]
            for mode,label in [('3_2','2 ms / 3 samples'),('5_5','5 ms / 5 samples')]])
    if 'rain' in sys.argv:
        combine('RainExposure',[(aircraft+' / '+label,f'M2_rain{code}',shot)
            for aircraft,shot in [('737-900ER','00_B739_rotate'),('DA42','01_DA42_rotate')]
            for label,code in [('0.65 ms',650),('1.25 ms',1250),('2.00 ms',2000)]])
    if 'ceiling' in sys.argv:
        combine('Ceiling',[(title,f'X3_cover{i}','00_B739_ring') for i,title in enumerate(
            ['Coverage setting 0.77','Coverage setting 0.90','Full setting','Full setting with denser clouds'])])
    if 'twilight' in sys.argv:
        combine('Twilight',[(label,f'X2_dusk{i}','00_B739_ring') for i,label in enumerate(
            ['Original sunset','Additional skylight','Two thirds stop lift','One and one third stops lift'])])
    if 'propeller' in sys.argv:
        combine('Propeller',[(title+' / '+label,'I2_aa'+mode,actor+'_outbound')
            for actor,title in [('01_DA42','DA42'),('02_C172P','C172P'),('00_B739','737-900ER')]
            for mode,label in [('1_0','Instantaneous'),('5_5','Five samples over five milliseconds')]])
    if 'dusk' in sys.argv:
        combine('Dusk',[(title,'T2_light1_2350',f'{i:02d}_{aircraft}_outbound')
            for i,(aircraft,title) in enumerate([('B739','Boeing 737-900ER'),('A320neo','Airbus A320neo'),
                ('DA42','Diamond DA42'),('C172P','Cessna 172P'),('DA62','Diamond DA62')])])
    if 'windsocks' in sys.argv:
        combine('Windsocks',[(label,f'S2_cone{i}','00_DA42_rotate') for i,label in enumerate(
            ['Calm','4 m/s toward northwest','8 m/s toward northwest','8 m/s toward southeast'])])
    if 'light' in sys.argv:
        for name,mode,shot in [('RoofLight','rigfilm','00_B739_ring'),('RunwayLight','foliage','00_B739_rotate')]:
            combine(name,[(label,f'E_fill{i}_{mode}',shot) for i,label in enumerate(
                ['Original sky fill','Additional sky fill','One third stop brighter and reduced falloff','Brighter with stronger haze'])])
    if 'weather' in sys.argv:
        combine('Precipitation',[
            ('Runway shower','M_shower','00_B739_rotate'),
            ('Twin departure on wet pavement','M_shower','01_DA42_rotate'),
            ('Longer rain exposure','M_passing','02_A320neo_land'),
            ('Reduced visibility','M_ceiling','00_B739_rotate'),
            ('Squall','M_squall','01_DA42_rotate'),
            ('Synthetic snow stress test','M_flakes','00_B739_rotate')])
    if 'wind' in sys.argv:
        combine('Wind',[(t,'X_sky'+str(i),'00_B739_ring') for i,t in
            [(0,'Daylight with scattered clouds'),(2,'Denser cloud layer'),(1,'Low sun')]])
