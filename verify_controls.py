"""Bounded integration run exercising the actual game and loopback HTTP control path."""
import http.client,threading,time,subprocess,json,sys
from PIL import Image,ImageDraw
import bridge
from flight import Fleet
from airframe_pose import animation
from sitegeo import ROOT,read_json,save_json,np,llh,enu

def exercise(conn):
    fleet=Fleet()
    motion_errors=[]
    def api(route,body=None,code=200):
        conn.request('GET' if body is None else 'POST','/v1/'+route,
                     None if body is None else json.dumps(body),{'Content-Type':'application/json'})
        response=conn.getresponse()
        value=json.loads(response.read())
        assert response.status==code,(response.status,route,value)
        return value
    def post(route,**data):return api(route,data,202)
    def query(count):
        state=api('observed')
        assert state['accepted']==count and state['rejected']==0,state
        return state
    def plan_error(state,skip=()):
        predicted=fleet.at(state['time_s'])
        err=[]
        for key,item in state['aircraft'].items():
            if key in skip:continue
            assert item['source']=='circuit'
            assert item['animation_source']=='circuit' and item['moving_sections']==(1 if key=='C172P' else 5),item
            spec=fleet.info[key]
            ref=animation(key,spec,state['time_s']+spec['offset'])
            angle=abs((item['shaft_deg']-ref['shaft_deg']+180)%360-180)
            motion_errors.append([abs(item['gear']-ref['gear']),abs(item['rpm']-ref['rpm']),angle])
            assert max(motion_errors[-1])<1e-5,(item,ref)
            err.append(float(np.linalg.norm(predicted[key][:3]-item['enu'])))
        assert max(err)<1e-4,err
        return max(err)
    initial=query(0)
    start=time.monotonic()
    while not initial['settled']:
        assert time.monotonic()-start<50
        time.sleep(.1)
        initial=query(0)
    assert initial['running'] and initial['rate']==3
    errors=[plan_error(initial)]
    pause=11.04
    post('replay/fleet',t=1,rate=0,seconds=pause)
    a=query(1)
    time.sleep(.2)
    b=query(1)
    assert b['frame']>a['frame'] and a['time_s']==b['time_s']==pause
    errors.append(plan_error(b))
    # Report coordinates are deliberately different from the actor position.
    post('report/C172P',t=1,lon=-81.045,lat=29.18,h=191)
    quiet=query(1)
    assert quiet['aircraft']==b['aircraft']
    settings=read_json('Data/daylight.json')
    observed={}
    for tick,name in enumerate(['haze','reference'],1):
        goal=dict(settings[name],t=tick)
        post('weather/site',**goal)
        check=query(1+tick)
        assert not check['settled']
        start_weather=time.monotonic()
        while not check['settled']:
            assert time.monotonic()-start_weather<9
            time.sleep(.04)
            check=query(1+tick)
        assert all(np.isclose(check['weather'][k],x,atol=1e-6) for k,x in goal.items()),check['weather']
        assert check['aircraft']==b['aircraft'] and check['cameras']==b['cameras']
        observed[name]=check['weather']
        api('weather/site',goal,400)
    post('truth/C172P',t=1,lon=-81.049,lat=29.184,h=78,heading=90,pitch=3,roll=-10)
    selected=query(4)
    errors.append(plan_error(selected,['C172P']))
    aircraft=selected['aircraft']['C172P']
    assert aircraft['source']=='override'
    override_error=float(np.linalg.norm(enu(-81.049,29.184,78)-aircraft['enu']))
    attitude_error=float(np.max(np.abs(np.array(aircraft['heading_pitch_roll'])-[90,3,-10])))
    assert override_error<.001 and attitude_error<.04,(aircraft,override_error,attitude_error)
    rig=read_json('Data/rig.json')
    eye=np.array(b['cameras']['cam0']['enu'])
    lon,lat,h=llh(eye+[0,0,1])
    post('rig/rig',t=1,lon=lon,lat=lat,h=h,heading=rig['heading_deg'],pitch=0,roll=0)
    post('camera/cam1',t=1,forward=.25,right=.35,up=.12,heading=58,pitch=19,roll=13)
    post('lens/cam1',t=1,fov=104,ev=13)
    moved=query(7)
    assert moved['aircraft']==selected['aircraft']
    c=moved['cameras']
    assert c['cam1']['fov']==104 and c['cam1']['ev']==13
    shift=np.array(c['cam0']['enu'])-eye
    baseline=np.linalg.norm(np.subtract(c['cam1']['enu'],c['cam0']['enu']))
    assert np.linalg.norm(shift-[0,0,1])<.001 and abs(baseline-np.linalg.norm([.25,.35,.12]))<1.e-6
    assert all(q['fov']==190 for k,q in c.items() if k!='cam1')
    time.sleep(.2)
    post('replay/fleet',t=2,seconds=28.48,rate=0)
    reset=query(8)
    assert reset['time_s']==28.48 and reset['seek_stamp']==2
    errors.append(plan_error(reset))
    api('replay/fleet',dict(t=1,seconds=777,rate=1),400)
    assert query(8)['time_s']==28.48
    post('replay/fleet',t=3,seconds=28.48,rate=1.5)
    p=query(9)
    t0=time.monotonic()
    samples=[]
    for i in range(12):
        time.sleep(.06)
        q=query(9)
        assert q['time_s']>p['time_s']
        errors.append(plan_error(q))
        samples.append((time.monotonic()-t0,q['time_s']-p['time_s']))
    ratio=float(np.polyfit(*np.asarray(samples).T,1)[0])
    assert abs(ratio-1.5)<.3,ratio
    phases={}
    count=9
    stamp=3
    for key,spec in fleet.info.items():
        if key=='C172P':continue
        phases[key]=[]
        d=8 if key in ('A320neo','B739') else 5
        for event,offset,target in [('liftoff',2+d/2,.5),('crosswind',0,0),('final',-d/2,.5),('touchdown',0,1)]:
            t=(spec['events'][event]+offset-spec['offset'])%spec['period']
            stamp+=1
            post('replay/fleet',t=stamp,seconds=t,rate=0)
            count+=1
            q=query(count)
            errors.append(plan_error(q))
            gear=q['aircraft'][key]['gear']
            assert abs(gear-target)<1e-6
            phases[key].append(gear)
    manual=dict(t=1,gear=.27,rpm=0)
    post('animation/B739',**manual)
    count+=1
    m=query(count)
    assert m['aircraft']['B739']['animation_source']=='manual'
    assert m['aircraft']['B739']['gear']==.27
    assert m['aircraft']['B739']['enu']==q['aircraft']['B739']['enu']
    api('animation/B739',manual,400)
    api('animation/C172P',manual,400)
    assert query(count)['aircraft']==m['aircraft']
    post('animation/B739',gear=.27,rpm=18,t=2)
    count+=1
    still=query(count)
    time.sleep(.22)
    moved=query(count)
    assert moved['time_s']==still['time_s']
    change=(moved['aircraft']['B739']['shaft_deg']-still['aircraft']['B739']['shaft_deg'])%360
    assert 5<change<150,change
    post('replay/fleet',t=stamp+1,seconds=pause,rate=0)
    q=query(count+1)
    errors.append(plan_error(q))
    for key,plane in q['aircraft'].items():
        for field,value in plane.items():
            prev=b['aircraft'][key][field]
            if isinstance(value,str):assert value==prev,(key,field,value,prev)
            else:assert np.allclose(value,prev,atol=1e-7,rtol=0),(key,field,value,prev)
    post('noise/cam3',t=1,electrons=740,read_e=3,seed=29)
    noisy=query(count+2)
    assert noisy['aircraft']==q['aircraft']
    for name,cam in noisy['cameras'].items():
        assert (cam['electrons'],cam['read_e'],cam['noise_key'])==((740,3,29+noisy['frame']) if name=='cam3' else (0,0,0))
    post('noise/cam3',t=2,electrons=0,read_e=0,seed=0)
    q=query(count+3)
    assert all(c['electrons']==0 for c in q['cameras'].values())
    # Every ID enters as a single packet. Keep all six eyes co-located.
    poses=[dict(kind='truth',id=k,lon=x['llh'][0],lat=x['llh'][1],h=x['llh'][2]+25,
                heading=359,pitch=4,roll=7) for k,x in q['aircraft'].items()]
    poses+=[dict(kind='rig',id='rig',lon=lon,lat=lat,h=h+1,heading=rig['heading_deg'],pitch=0,roll=0)]
    poses+=[dict(kind='camera',id=camera['id'],forward=0,right=0,up=0,heading=camera['yaw'],
                 pitch=camera['pitch'],roll=camera['roll']) for camera in rig['cameras']]
    count+=4
    post('poses/scene',t=10,items=poses)
    group=query(count)
    assert group['poses']==dict(t=10,count=1,size=12,applied_s={p['id']:10 for p in poses})
    for p in poses[:5]:
        x=group['aircraft'][p['id']]
        assert x['source']=='override' and np.linalg.norm(enu(p['lon'],p['lat'],p['h'])-x['enu'])<.001
    for x in group['cameras'].values():
        assert np.linalg.norm(np.subtract(x['enu'],eye)-[0,0,2])<.001
    # Exercise game's own rejection path separately from the validated HTTP adapter.
    first=dict(poses[0],h=999)
    last=poses[-1]
    failures=[(10,[first]),(11,[first,first]),(11,[first,dict(last,kind='report')]),
              (11,[first,dict(last,roll=181)]),(11,[first,dict(last,pitch=True)]),
              (11,[first,dict(last,extra=0)]),(11,[first,None])]
    for t,items in failures:
        payload=json.dumps(dict(kind='poses',id='scene',t=t,items=items)).encode()
        bridge.hub.sock.sendto(payload,('127.0.0.1',49008))
    payload=json.dumps(dict(kind='poses',id='scene',t=11,items=[first])).encode()
    malformed=[payload.ljust(4097,b' '),payload+b'\0']
    for packet in malformed:
        bridge.hub.sock.sendto(packet,('127.0.0.1',49008))
    invalid=len(failures)+len(malformed)
    time.sleep(.22)
    rejected=api('observed')
    assert rejected['accepted']==count and rejected['rejected']==invalid,rejected
    assert rejected['poses']==group['poses'] and rejected['aircraft']==group['aircraft']
    assert rejected['cameras']==group['cameras']
    post('replay/fleet',t=stamp+2,seconds=pause,rate=0)
    q=api('observed')
    assert q['accepted']==count+1 and q['rejected']==invalid
    assert not set(q['poses']['applied_s']).intersection(fleet.info)
    errors.append(plan_error(q))
    return dict(atomic_poses=group['poses'],rollback_checks=invalid,accepted=q['accepted'],rejected=q['rejected'],per_lens_noise=True,report_isolated=True,paused_s=pause,
        gear_samples=phases,max_error_gear_rpm_deg=np.max(motion_errors,axis=0).tolist(),manual_turn_deg=change,
        circuit_max_error_m=max(errors),override_error_m=override_error,attitude_frame_diff_deg=attitude_error,
        rig_shift_enu=shift.tolist(),cam1_baseline_m=baseline,cam1_ev=c['cam1']['ev'],cam1_fov=c['cam1']['fov'],
        requested_rate=1.5,measured_rate=ratio,observed_samples=samples,weather=observed)

def run():
    exe='C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
    cmd=[exe,str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash',
         '-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsControlQA']
    layered='--layered' in sys.argv
    if layered:cmd.append('-OpticsLayered')
    suffix='_layered' if layered else ''
    log=ROOT/f'Results/controls{suffix}.log'
    with bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler) as service,log.open('wb') as f:
        threading.Thread(target=service.serve_forever,daemon=True).start()
        # Four synchronous QA image writes can stall the game thread on a cold start.
        # Real-time clients retain the short response budget.
        bridge.hub.observer_timeout=5.
        conn=http.client.HTTPConnection(*service.server_address,timeout=6)
        job=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
        try:
            start=time.monotonic()
            while b'Optics listening 127.0.0.1:49008 for 12 tracks' not in log.read_bytes():
                assert job.poll() is None and time.monotonic()-start<85
                time.sleep(.1)
            result=exercise(conn)
            print(result,flush=True)
        finally:
            conn.close()
            service.shutdown()
            job.wait(timeout=100)
    assert job.returncode==0 and b'Optics control QA complete shots=4' in log.read_bytes()
    sheet=Image.new('RGB',(1500,534),'#0e1721')
    draw=ImageDraw.Draw(sheet)
    for i,label in enumerate(['Paused','Override']):
        with Image.open(ROOT/f'Sim/Saved/Optics/{label}.png') as im:
            assert np.std(np.asarray(im)[:,:,:3])>10
            sheet.paste(im.convert('RGB').resize((750,500),Image.Resampling.LANCZOS),(i*750,34))
        draw.text((i*750+12,10),['Paused at 11.04 seconds','C172P override   /   mast +1 m   /   cam1 displaced, 104 deg, EV 13'][i],fill='white')
    sheet.save(ROOT/f'Results/Controls{suffix}.png')
    board=Image.new('RGB',(1536,546),'#0e1721')
    pen=ImageDraw.Draw(board)
    values=[]
    for i,name in enumerate(['Paused','Haze','Restored']):
        with Image.open(ROOT/f'Sim/Saved/Optics/{name}.png') as im:
            im=im.convert('RGB')
            values.append(np.array(im,dtype=np.int16))
            crop=im.crop((0,0,im.width//3,im.height//2))
            board.paste(crop.resize((512,512),Image.Resampling.LANCZOS),(512*i,34))
            pen.text((512*i+12,10),['cam0    /    reference','same frame    /    denser haze','same frame    /    restored'][i],fill='white')
    board.save(ROOT/f'Results/Weather{suffix}.png')
    result['layered']=layered
    result['haze_mae']=float(abs(values[1]-values[0]).mean())
    result['restore_mae']=float(abs(values[2]-values[0]).mean())
    print('Atmosphere',result['haze_mae'],result['restore_mae'])
    save_json(f'Results/controls{suffix}.json',result)
    assert result['haze_mae']>1 and result['restore_mae']<.5
if __name__=='__main__':run()
