"""Build a review index from completed sessions. Keep frames and attribution intact."""
from pathlib import Path
from html import escape
from fractions import Fraction
import csv,json,subprocess,sys,os,statistics as stats
ROOT=Path(__file__).resolve().parent/'Results/Overnight'
OUT=ROOT/'Review'
OUT.mkdir(exist_ok=True)
def read(path,default=None):return json.loads(path.read_text('utf8')) if path.exists() else default
def write(path,text):
    tmp=path.with_suffix('.tmp'+path.suffix)
    tmp.write_text(text,'utf8')
    tmp.replace(path)
def inspect(path,frames,size):
    # Count decoded frames. Fail on corrupt packets or missing image planes.
    cmd=['ffprobe','-v','error','-threads','2','-select_streams','v:0','-count_frames','-show_entries',
         'stream=codec_name,pix_fmt,width,height,duration,avg_frame_rate,nb_read_frames','-of','json',str(path)]
    r=subprocess.run(cmd,check=True,capture_output=True)
    if r.stderr:raise ValueError(r.stderr[:160])
    v=json.loads(r.stdout)['streams'][0]
    assert v['codec_name']=='h264' and v['pix_fmt']=='yuv420p',v
    assert [v['width'],v['height']]==size and int(v['nb_read_frames'])==frames,v
    assert abs(float(v['duration'])-frames/30)<.055 and abs(float(Fraction(v['avg_frame_rate']))-30)<.025,v
    return v
def export(name,rows):
    if not rows:return
    path=OUT/name
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    tmp.replace(path)
def reels(tag,name,cases=None):
    files=sorted((ROOT/tag).glob('*/Live.mp4'))
    if cases is not None:files=[files[i] for i in cases]
    merge(files,name)
def merge(files,name):
    if not files:return
    frames=0;size=None
    for p in files:
        info=read(p.parent/'film.json')
        assert size in (None,info['size'])
        size=info['size'];frames+=info['frames']
    listing=OUT/(name+'.txt')
    spec=''.join("file '../"+p.relative_to(ROOT).as_posix()+"'\n" for p in files)
    path=OUT/(name+'.mp4')
    if path.exists() and listing.exists() and listing.read_text('utf8')==spec and path.stat().st_mtime>=max(p.stat().st_mtime for p in files):return
    write(listing,spec)
    tmp=path.with_suffix('.new.mp4')
    subprocess.run(['ffmpeg','-hide_banner','-v','error','-y','-f','concat','-safe','0','-i',str(listing),'-c','copy','-movflags','+faststart',str(tmp)],check=True)
    inspect(tmp,frames,size)
    tmp.replace(path)
    print(name,frames,size,flush=True)
def collect(tags):
    metrics=[];optics=[];videos=[]
    cache=read(OUT/'verified.json',{})
    for d in sorted(ROOT.iterdir()):
        if not d.is_dir() or (tags and d.name not in tags):continue
        if read(d/'state.json',{}).get('stage')!='complete':continue
        req=read(d/'request.json',{})
        if req.get('offline') or d.name.startswith('smoke'):continue
        for case,a in read(d/'bench.json',{}).items():
            loc=d/case
            trial=read(loc/'trial.json',{})
            movie=read(loc/'film.json')
            if not trial:continue
            lenses=trial['lenses'];active=req.get('active',len(lenses))
            fps=a['delivery_fps']
            eye=lenses['cam0']
            row=dict(session=d.name,case=case,actor=trial['actor'],active=active,edge=trial['edge'],cube=trial['cube'],grid=trial['grid'],
               limit_hz=trial['hz'],**a,frames='',repeats='',duration_s='',loaded_pct=trial.get('progress'),elevation=trial['weather']['sun_elevation'],
               fog=trial['weather']['fog_density'],video='')
            for i,l in list(lenses.items())[:active]:
                optics.append(dict(session=d.name,case=case,eye=i,width=trial['edge'],height=l.get('height',trial['edge']),
                   projection=['equidistant','rectilinear','equisolid','stereographic'][l.get('projection',0)],
                   fit=['circle','width','diagonal'][l.get('fit',1)],fov_deg=l['fov'],focal_px=l.get('f_px',''),cx=l.get('cx',''),
                   cy_cropped=l.get('cy',0)-(trial['edge']-l.get('height',trial['edge']))/2,enu_m=l['enu'],forward=l['forward']))
            if movie:
                assert 'Google' in (trial.get('maps') or '') and trial['progress']>=99.99
                p=loc/'Live.mp4'
                key=p.relative_to(ROOT).as_posix()
                serials=movie['serials']
                assert len(serials)==movie['frames'] and all(i<=j for i,j in zip(serials,serials[1:]))
                assert len(serials)-len(set(serials))==movie['held_slots'],key
                stamp=[p.stat().st_size,p.stat().st_mtime_ns,movie['frames'],movie['size']]
                if cache.get(key,{}).get('stamp')!=stamp:
                    cache[key]=dict(stamp=stamp,decode=inspect(p,movie['frames'],movie['size']))
                    write(OUT/'verified.json',json.dumps(cache,indent=1))
                row.update(video=key,frames=movie['frames'],repeats=movie['held_slots'],duration_s=movie['seconds'])
                videos.append(row)
            metrics.append(row)
    return metrics,optics,videos

def main():
    tags=sys.argv[1:]
    rows,optics,films=collect(tags)
    if not rows:raise ValueError('No completed sessions selected')
    print(len(rows),'trials,',len(films),'decoded videos')
    if tags:return
    export('trials.csv',rows);export('optics.csv',optics)
    from optical_sampling import study
    study()
    from night_coverage import study_ring
    coverage=study_ring()
    controls=''
    if (OUT/'Array.html').is_file():
        controls+='<a href="Array.html">Six synchronized cameras at native resolution</a> &nbsp; '
    if (OUT/'Lossless.html').is_file():
        controls+='<a href="Lossless.html">Lossless RGB and playback comparisons</a> &nbsp; '
    if (OUT/'Native.html').is_file():
        controls+='<a href="Native.html">Full-resolution single-camera films and sensor measurements</a> &nbsp; '
    for stamp,angle in ((1500,'High sun'),(2270,'Low sun')):
        if (OUT/f'Sun{stamp}.png').is_file():
            controls+=f'<a href="Sun{stamp}.png">{angle} aircraft shadows</a> &nbsp; '
        if (OUT/f'Subrow{stamp}.png').is_file():
            controls+=f'<a href="Subrow{stamp}.png">{angle} sampling</a> &nbsp; '
    for filename,label in [('roof_regions','Roof finish'),('meadow','Grass coverage'),('weather_regions','Weather contrast'),
                           ('wind','Cloud motion'),('particle_response','Precipitation'),('shutter_check','Shutter integration'),
                           ('passage_check','Framing margin'),('row_integration','Row exposure'),('overcast','Overcast exposure'),
                           ('field_contrast','Runway contrast'),('film_detail','First-frame compression'),
                           ('native_bounds','Aircraft size in the lens comparison'),('sensor_rays','Cross-lens alignment'),
                           ('skyline_coverage','Skyline changes with distant tiles'),
                           ('fan_alignment','A320neo comparison timing'),
                           ('reel_inventory','Verified reel inventory'),
                           ('cadence','Frame alignment and repeat counts'),
                           ('daylight','Runway contrast and fog density'),
                           ('patina','Metal panel finish comparison'),
                           ('pair_quality','Two-camera timing and aircraft detail'),
                           ('noise_transfer','Sensor noise after encoding'),('native_pace','Six-camera performance'),
                           ('native_runs','Individual recording runs'),('veil','Optical scatter'),
                           ('split_detail','Independent aircraft resolution'),('skyflow','Sky transport'),('volume_check','Cloud texture'),
                           ('inset_detail','Ground texture'),('terminal_regions','Fine foliage'),
                           ('fleet_duty','Shared rendering time'),('fleet_roi','Aircraft pixel differences'),
                           ('depth_comparison','Matched poses'),('resize_cost','Video scaling time'),
                           ('shoulder_curve','Camera transfer'),('shoulder_trial','Response field test'),
                           ('parking_finish','Parking surfaces'),('cut_0_1','Mowing contrast'),('cut_1_2','Short grass contrast'),
                           ('wind_geometry','Wind fixture projection'),('fabric_motion','Wind fixture motion'),
                           ('canopy_sightline','Local lidar coverage'),('lamp_placement','Lamp locations'),('lamp_flashes','Strobe timing'),
                           ('wet_registration','Wet runway placement'),('shimmer','Refractive displacement'),
                           ('sunlight_check','Aircraft shadow alignment'),('fan_light','A320neo engine light'),
                           ('aisle_check','Car park weathering'),
                           ('ridge_check','Skyline texture'),('south_check','South canopy'),('shed_regions','Hangar materials'),('encoder','Video encoding'),
                           ('tree_regions','Tree texture'),('branch_profile','Crown geometry'),
                           ('supports','Surveyed supports'),('support_pixels','Thin support checks'),
                           ('shutter_aa','Supersampled shutter'),('I_sample_weights','Shutter weights'),
                           ('I2_aa_weights','Repeated shutter weights'),('sky_colour','Sky colour'),
                           ('Wind_chapters','Cloud film timings'),('Precipitation_chapters','Weather film timings')]:
        if (OUT/(filename+'.csv')).is_file():controls+=f'<a href="{filename}.csv">{label} CSV</a> &nbsp; '
    if (OUT/'SensorScale.png').is_file():controls+='<a href="SensorScale.png">Wingspan and field of view</a> &nbsp; '
    if (OUT/'RingSampling.png').is_file():controls+='<a href="RingSampling.png">Pixel sampling</a> &nbsp; '
    if (OUT/'FleetDepth.png').is_file():controls+='<a href="FleetDepth.png">Fleet depth comparison</a> &nbsp; '
    if (OUT/'wing_stability.csv').is_file():controls+='<a href="wing_stability.csv">Wing contrast over time</a> &nbsp; '
    from night_timings import rates
    if rates():controls+='<a href="timing_summary.csv">Repeated trials CSV</a> &nbsp; <a href="delivery.csv">Delivery timing CSV</a> &nbsp; '
    if (OUT/'display_timing.csv').is_file():controls+='<a href="display_timing.csv">Simulated preview timing CSV</a> &nbsp; '
    if (OUT/'live_preview.csv').is_file():controls+='<a href="live_preview.csv">Live preview timing CSV</a> &nbsp; '
    if (OUT/'preview_summary.csv').is_file():controls+='<a href="preview_summary.csv">Preview timing across three trials</a> &nbsp; '
    if (OUT/'PreviewTiming.png').is_file():controls+='<a href="PreviewTiming.png">Live frame ages and holds</a> &nbsp; '
    if (OUT/'SunField.png').is_file():controls+='<a href="SunField.png">Solar disk across four cameras</a> · <a href="sun_field.csv">Solar response by camera</a> &nbsp; '
    if (OUT/'dome_check.csv').is_file():controls+='<a href="dome_check.csv">Fisheye wind and cloud texture</a> · <a href="dome_seams.csv">Sky brightness in adjacent views</a> &nbsp; '
    if (OUT/'roof_metrics.csv').is_file():
        controls+='<a href="roof_metrics.csv">Final runway and six-camera timing</a> &nbsp; '
    if (OUT/'camera_records.json').is_file():
        controls+='<a href="camera_records.json">Simulation camera records</a> · <a href="camera_records.csv">Lens and mount table</a> &nbsp; '
    for panel,caption in [('RoofDetail','Earlier and revised runway views'),('GateDetail','1280 vs 1536 pixels')]:
        if (OUT/(panel+'.png')).is_file():
            controls+=f'<a href="{panel}.png">{caption}</a> · <a href="{panel}.csv">Camera settings and spans</a> &nbsp; '
    if (OUT/'daylight_crops.csv').is_file():
        for model,caption in [('B739','737'),('C172P','Cessna')]:
            if (OUT/f'Daylight{model}.png').is_file():
                controls+=f'<a href="Daylight{model}.png">{caption} at three fog densities</a> &nbsp; '
        controls+='<a href="daylight_crops.csv">Range and local contrast at each position</a> &nbsp; '
    if (OUT/'shoulder_trial.csv').is_file():controls+='<a href="shoulder_trial.csv">Tone response measurements CSV</a> &nbsp; '
    if (OUT/'response.csv').is_file():controls+='<a href="response.csv">Sensor response CSV</a> &nbsp; '
    from night_exposure import audit
    if audit():controls+='<a href="exposure.csv">Directional exposure CSV</a> &nbsp; '
    if (ROOT/'K_line1_768').is_dir():
        from measure_cables import study as strand_study
        if strand_study():controls+='<a href="cables.csv">Power line contrast CSV</a> &nbsp; '
    if coverage:
        from ring_baseline import measure
        measure()
        from ring_tilt_study import run as tilt_study
        tilt_study()
        controls+='<a href="coverage.csv">Six-camera coverage CSV</a> &nbsp; <a href="mount_sensitivity.csv">Mount sensitivity CSV</a> &nbsp; <a href="tilt_candidates.csv">Tilt study CSV</a>'
    for tag,name in [('flight01','Departures'),('A_skyfit','Lenses'),('A_nearpass','Flybys'),('F_close_1','Climb'),('F_close_0','Underwing')]:
        if any(r['session']==tag for r in films):reels(tag,name)
    # Source lists contain only fully loaded, verified takes and retain credits.
    for name,prefix,case in [('Ring','P_ring','00_B739_ring'),('Weather','C_','00_B739_rotate'),('Approach','C_','02_A320neo_land')]:
        takes=[r for r in films if r['session'].startswith(prefix) and r['case']==case]
        if name!='Ring':takes.sort(key=lambda r:-r['elevation'])
        if len(takes)>=2:
            sources=[ROOT/r['video'] for r in takes]
            if len(set(tuple(read(p.parent/'film.json')['size']) for p in sources))==1:merge(sources,name)
    if any(r['session']=='N_native' for r in films):reels('N_native','SensorScale')
    sections=[]
    for tag in dict.fromkeys(r['session'] for r in rows):
        items=[r for r in rows if r['session']==tag]
        links=[]
        for r in items:
            label=escape(r['case'])
            if r['video']:label=f"""<a href="../{escape(r['video'])}">{label}</a>"""
            count=f"{r['repeats']} / {r['frames']}" if r['frames'] else '—'
            links.append(f"""<tr><td>{label}</td><td>{r['delivery_fps']:.2f}</td><td>{r['wall_speed']:.3f}×</td>
            <td>{r['p50_age_ms']:.1f} / {r['p95_age_ms']:.1f}</td><td>{r['skipped']}</td><td>{count}</td></tr>""")
        first=items[0]
        sections.append(f"""<details><summary>{escape(tag)} · {first['active']} camera(s) · {first['edge']} px · {stats.median(r['delivery_fps'] for r in items):.2f} fps median</summary>
         <table><thead><tr><th>Take</th><th>Live fps</th><th>Speed</th><th>Age ms p50 / p95</th><th>Missed</th><th>Holds / frames</th></tr></thead>
         <tbody>{''.join(links)}</tbody></table></details>""")
    titles={'Runway':'Runway before and after','Climb':'Five aircraft in climb','Underwing':'Underwing views','Response':'Lens softness and sensor noise',
        'Departures':'Five departures','Lenses':'Projections and sensor fits',
        'Flybys':'Closer passes','Ring':'Six viewing directions','Weather':'Visibility and weather','Approach':'Approach and landing'}
    titles['SensorScale']='Six lenses at native pixel scale'
    titles['Skyline']='Tree cover and skyline detail'
    titles['Wind']='Cloud motion across six cameras'
    titles['Precipitation']='Visibility in rain and snow'
    titles['Dusk']='Five departures in the evening light'
    titles['Exposure']='Aircraft motion at 2 ms and 5 ms'
    for name,caption in [('SquareArray','Four configurations of the synchronized six-camera rig'),
                         ('RoofPair','Earlier and revised runway footage at the same scale'),
                         ('Cumulus','Cloud detail across two rectilinear cameras'),
                         ('CloudDome','Cloud detail at 190°'),
                         ('Cadence','Six-camera playback at 768, 896 and 1024 pixels'),
                         ('SunAngles','Runway shadows at two sun angles'),
                         ('Rooftop','MicaPlex runway footage'),
                         ('FineGate','1536 × 864 runway flights'),
                         ('Daylight','Daytime visibility from the rooftop'),
                         ('ParkRoofs','Park roof finishes under morning and afternoon sun'),
                         ('DualExposure','Two cameras at 2 and 5 ms across five aircraft'),
                         ('SolarResponse','Solar radiance sensitivity study'),
                         ('LensScatter','Lens scatter at four strengths'),
            ('EngineLight','A320neo intake and fan appearance'),
            ('ParkingLight','Parking aisle at two sun angles'),
            ('SensorPairs','Eight lens and sensor comparisons at native pixel scale'),
            ('Readout','Three millisecond exposures with global and rolling readout'),
            ('OvercastRange','Mist and visibility under a cloud deck'),
            ('CloudVolume','Cloud structure and sampling distance'),
            ('CloudDrift','Climb under three cloud motion settings'),
            ('CloudExposure','Overcast light across the array'),('LowContrast','Runway exposure in overcast light'),
            ('Passage','Five full passes at 5 ms exposure'),('Context','Tight and wide views at 1280 px input'),
            ('ContextShutter','Tight and wide views at 768 px input and 5 ms'),
            ('Rotation','Takeoff at native resolution'),('Touchdown','Landing at native resolution'),
            ('RunwayPair','Five aircraft from paired lenses'),('Conditions','Runway passes in five weather settings')]:
        if (OUT/(name+'_chapters.csv')).exists():
            titles[name]=caption
            controls+=f'<a href="{name}_chapters.csv">{name} chapters</a> &nbsp; '
    if (OUT/'arc_framing.csv').exists():controls+='<a href="arc_framing.csv">Runway framing estimates</a> &nbsp; '
    if (OUT/'arc_buildings.csv').exists():controls+='<a href="arc_buildings.csv">Local building sightlines</a> &nbsp; '
    if (OUT/'Events.html').exists():controls+='<a href="Events.html">Full frames at liftoff and touchdown</a> &nbsp; '
    if (OUT/'Site.html').is_file():controls+='<a href="Site.html">Compare rooftop views</a> · <a href="inset_bounds.csv">Ground change by region</a> · <a href="inset_detail.csv">Ground detail measurements</a> &nbsp; '
    if (OUT/'Exposure_chapters.csv').is_file():controls+='<a href="Exposure_chapters.csv">Aircraft exposure chapters</a> &nbsp; '
    if (OUT/'shutter_validation.csv').is_file():controls+='<a href="shutter_validation.csv">Shutter repeatability CSV</a> &nbsp; '
    if (OUT/'RainExposure.mp4').is_file():
        controls+='<a href="RainExposure.mp4">Raindrop exposure on two departures</a> · <a href="RainExposure_chapters.csv">Settings</a> &nbsp; '
    if (OUT/'Ceiling.mp4').is_file():
        controls+='<a href="Ceiling.mp4">Cloud coverage across the six views</a> · <a href="Ceiling_chapters.csv">Settings</a> &nbsp; '
    for name,caption in [('Twilight','Low sun at 9.8° in four exposure settings'),('Propeller','Instantaneous and 5 ms aircraft exposure')]:
        if (OUT/(name+'.mp4')).is_file():
            controls+=f'<a href="{name}.mp4">{caption}</a> · <a href="{name}_chapters.csv">Settings</a> &nbsp; '
    if (OUT/'Dusk_chapters.csv').is_file():controls+='<a href="Dusk_chapters.csv">Evening flight timings</a> &nbsp; '
    if (OUT/'Windsocks.mp4').is_file():
        controls+='<a href="Windsocks.mp4">Wind indicator video</a> · <a href="Windsocks_chapters.csv">Settings</a> &nbsp; '
    for name,caption in [('RoofLight','Six fisheyes'),('RunwayLight','Two runway cameras')]:
        if (OUT/(name+'.mp4')).is_file():
            controls+=f'<a href="{name}.mp4">{caption} in four lighting tests</a> · <a href="{name}_chapters.csv">Settings</a> &nbsp; '
    if (OUT/'split_detail.csv').exists() and (OUT/'ring_recording.csv').exists():
        import csv as csvreader
        with (OUT/'split_detail.csv').open(encoding='utf-8-sig') as stream:
            detail=list(csvreader.DictReader(stream))
        with (OUT/'ring_recording.csv').open(encoding='utf-8-sig') as stream:
            captured=[r for r in csvreader.DictReader(stream) if r['run'].startswith('J3_rigfilm1024_')]
        if captured:
            controls+='<details><summary>Six independent viewpoints at different aircraft resolutions</summary>'
            controls+='<p>All six sensors and their scenery stay at 1024 px. Only the moving layer changes. Each speed is from one 18-second recording. Holds count repeated video frames at 30 fps. The image links compare fixed crops at identical simulated times against the full-resolution reference.</p>'
            controls+='<table><thead><tr><th>Aircraft cube face</th><th>Live fps</th><th>Holds</th><th>95th percentile age</th><th>Peak pixel change</th><th>Views</th></tr></thead><tbody>'
            for r in sorted(captured,key=lambda v:-int(v['fleet_cube'])):
                width=int(r['fleet_cube'])
                diff=[int(d['peak']) for d in detail if int(d['fleet_cube'])==width]
                if width!=1024 and not diff:continue
                comparison=f'<a href="Split{width}.png">Compare crops</a>' if diff else 'Reference'
                clip='../'+r['run']+'/00_B739_ring/Live.mp4'
                controls+=f'<tr><td>{width} px</td><td>{r["fps"]}</td><td>{r["held_percent"]}%</td><td>{r["p95_age_ms"]} ms</td><td>{max(diff,default=0)} / 255</td><td><a href="{clip}">Watch</a> · {comparison}</td></tr>'
            controls+='</tbody></table><p>Peak change is the largest channel difference in the projected aircraft windows across eleven poses. A small average error can hide a missing glint or wingtip.</p></details>'
    if (OUT/'fleet_roi.csv').exists():
        if (OUT/'ring_recording.csv').exists():
            controls+='<a href="ring_recording.csv">Six-camera recording continuity</a> &nbsp; '
        import csv as csvreader
        with (OUT/'timing_summary.csv').open(encoding='utf-8-sig') as stream:
            depth=[r for r in csvreader.DictReader(stream) if r['run'].startswith('J_rigbench')]
        if len(depth)==4:
            controls+='<details><summary>Six-camera rendering speed and image differences</summary>'
            controls+='<p>Each sensor has a 190° equidistant lens and its own view of the site. The experimental mode reuses aircraft depth across cameras when the aircraft are distant and separated. It falls back to independent views near a flyby or overlap. Thin wings and glints can shift at individual pixels. Use independent views as the reference.</p>'
            controls+='<table><tr><th>Square sensor</th><th>Aircraft rendering</th><th>Median fps</th><th>Median age</th><th>95th percentile age</th></tr>'
            for r in depth:
                mode='Adaptive sharing' if r['run'].endswith('_1') else 'Independent'
                controls+=f'<tr><td>{r["edge"]} px</td><td>{mode}</td><td>{float(r["median_fps"]):.1f}</td><td>{float(r["p50_age_ms"]):.1f} ms</td><td>{float(r["p95_age_ms"]):.1f} ms</td></tr>'
            controls+='</table><p>Three 24-second runs per mode with recording disabled. Frame rates include fallback periods. <a href="FleetDepth.png">Inspect enlarged samples</a> from a separate 1024 px test.</p></details>'
    if (OUT/'FanPair.mp4').is_file():
        titles['FanPair']='A320neo fan finish at landing and takeoff'
    if (OUT/'Cadence.mp4').is_file():
        titles['Cadence']='Six-camera playback at 768, 896 and 1024 pixels'
    if (OUT/'LensGrid.mp4').is_file() and (OUT/'lens_grid.csv').is_file():
        titles['LensGrid']='One direction across six lenses and sensor shapes'
        controls+='<a href="lens_grid.csv">Six lens settings and timing offsets</a> &nbsp; '
    links=[('FieldReview.md','Viewing guide'),('Benchmarks.md','Performance'),('Events.html','Flight events'),('Array.html','Six cameras'),('Native.html','Lenses'),
           ('Lossless.html','Lossless video'),('Site.html','Site comparisons')]
    nav=' · '.join(f'<a href="{path}">{label}</a>' for path,label in links if (OUT/path).is_file())
    if (OUT/'chapter_proof.csv').is_file():
        controls+='<a href="chapter_proof.csv">Decoded frame checks for four reels</a> &nbsp; '
    priority=['Rooftop','RoofPair','RunwayPair','LensGrid','SquareArray','Conditions','FineGate','Daylight',
              'Cadence','SensorPairs','CloudDome','Cumulus','Rotation','Touchdown','DualExposure','ParkRoofs']
    ordered=[key for key in dict.fromkeys(priority+list(titles)) if key in titles and (OUT/(key+'.mp4')).exists()]
    nav+='<p>'+' &nbsp; '.join(f'<a href="#{key}">{titles[key]}</a>' for key in ordered[:10])+'</p>'
    def card(s):
        still=OUT/'Posters'/f'{s}.png'
        media='preload="metadata"'
        actions=[f'<a href="{s}.mp4">Open video</a>']
        if still.is_file() and still.stat().st_mtime_ns>=(OUT/f'{s}.mp4').stat().st_mtime_ns:
            media=f'preload="none" poster="Posters/{s}.png"'
            actions.append(f'<a href="Posters/{s}.png">Full resolution still</a>')
        if (OUT/f'{s}_chapters.csv').is_file():
            actions.append(f'<a href="{s}_chapters.csv">Chapters and timing</a>')
        actions.append('<a href="#top">Back to top</a>')
        return f'<article id="{s}"><h2>{titles[s]}</h2><video controls playsinline aria-label="{escape(titles[s])}" {media} src="{s}.mp4"></video><p>{" · ".join(actions)}</p></article>'
    cards=''.join(card(s) for s in ordered)
    write(OUT/'index.html','''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>KDAB · MicaPlex optics</title><style>body{background:#10181d;color:#f4f6f7;font:16px/1.55 system-ui;max-width:1160px;margin:auto;padding:4vw}
    a{color:#7ddbcc}h1{font-size:clamp(30px,5vw,65px);margin:.2em 0;letter-spacing:-.04em}p{max-width:76ch;color:#c7d4da}
    video{display:block;width:100%;max-height:73vh;background:#05090b}summary{cursor:pointer;padding:1em 0;border-top:1px solid #344750}
    table{width:100%;text-align:left;font-variant-numeric:tabular-nums}th,td{padding:.4em}details{overflow:auto}</style>
    <main id="top"><h1>KDAB / MicaPlex</h1>'''+nav+'''
    <details><summary>Measurements, chapters and calibration checks</summary>
    <a href="trials.csv">Performance CSV</a> &nbsp; <a href="optics.csv">Camera geometry CSV</a> &nbsp; <a href="sampling.csv">Geometric sampling CSV</a>
    <br>'''+controls+'''</details><p>Simulated rooftop footage. Each reel joins live takes without changing their speed.
    File playback is 30 fps. A held frame repeats the last delivered image. No synthesized motion.
    Camera dimensions exclude the credit strip and layout margins.</p>
    <p>Sampling estimates project nominal wingspans onto the simulated sensor. A span is counted when both endpoints and the center fall inside its active field.
    Occlusion, haze, blur and noise can reduce what the camera actually resolves. No aircraft detection is performed.</p>'''+cards+'''<h2>Test runs</h2>
    <p>Live fps counts received updates for the active array. Age includes GPU readback through receipt on this PC.
    Missed counts gaps in published sequence numbers during the sample. GPU skips are reported separately in the timing files.
    Estimated 30 Hz holds model a live display sampled at 16 different clock offsets. The film tables count actual encoded holds.
    Speed compares simulation time with wall time. Timings exclude tile loading and camera setup. Click a take to play it.</p>'''+''.join(sections)+'</main></html>')
if __name__=='__main__':main()
