"""Exercise the HTTP interface with an isolated UDP sink instead of a running UE process."""
import threading,http.client,json,socket
import bridge
from unittest.mock import patch
import optics_mcp
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sink,bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler) as service:
    sink.bind(('127.0.0.1',0));sink.settimeout(.25)
    class Local:
        def sendto(self,data,addr):
            assert addr==('127.0.0.1',49008)
            return sink.sendto(data,sink.getsockname())
    threading.Thread(target=service.serve_forever,daemon=True).start()
    http=http.client.HTTPConnection(*service.server_address,timeout=2)
    def post(path,d,status):
        http.request('POST','/v1/'+path,json.dumps(d),{'Content-Type':'application/json'})
        res=http.getresponse()
        msg=json.loads(res.read())
        assert res.status==status,msg
    with patch.object(bridge.hub,'sock',Local()):
        p=dict(t=1,lon=-81.05,lat=29.18,h=22)
        a=dict(p,heading=250,roll=15,pitch=2)
        post('truth/C172P',a,202)
        assert json.loads(sink.recv(4096))==dict(a,kind='truth',id='C172P')
        post('truth/C172P',a,400)
        motion=dict(t=1,gear=.32,rpm=1870)
        post('animation/DA42',motion,202)
        assert json.loads(sink.recv(4096))==dict(motion,id='DA42',kind='animation')
        post('animation/DA42',motion,400)
        post('animation/C172P',motion,400)
        for bad in [dict(gear=-.001),dict(gear=1.0001),dict(rpm=True),dict(rpm=10001),dict(rpm=-1)]:
            post('animation/DA42',dict(motion,t=2,**bad),400)
        post('report/C172P',dict(p,lon=-81.04),202)
        assert bridge.hub.align_reports(1,-1)=={'C172P':dict(p,lon=-81.04)}
        assert not bridge.hub.align_reports(1.025,-1)
        post('report/C172P',dict(p,t=1.25,lon=-81.06,h=28),202)
        post('report/C172P',dict(p,t=1.1),400)
        mid=bridge.hub.align_reports(1.125,-1)['C172P']
        assert abs(mid['lon']+81.05)<1.e-9 and mid['h']==25
        post('report/C172P',dict(p,t=1.501),202)
        assert not bridge.hub.align_reports(1.26,-1)
        post('report/DA42',dict(p,lon=179),202)
        post('report/DA42',dict(p,t=1.125,lon=-179),202)
        assert abs(bridge.hub.align_reports(1.0625,-1)['DA42']['lon'])==180
        post('vision/reacquire',dict(epoch=1),503)
        post('truth/C172P',dict(a,t=2,h=float('nan')),400)
        post('rig/rig',a,202)
        assert json.loads(sink.recv(4096))['kind']=='rig'
        post('camera/cam0',dict(t=1,forward=.1,right=0,up=.01,pitch=5,heading=45,roll=0),202)
        assert json.loads(sink.recv(4096))['id']=='cam0'
        post('lens/cam5',dict(t=1,fov=150,ev=16),202)
        assert json.loads(sink.recv(4096))==dict(id='cam5',kind='lens',t=1,fov=150,ev=16)
        post('lens/cam5',dict(t=2,fov=250,ev=10),400)
        from optical_calibration import preset
        full=preset('orthographic',160,t=2)
        for bad in [dict(k1=-1.),dict(k4=1.),dict(cy_norm=True),dict(cx_norm=1.01),
                    dict(focal_norm=.04),dict(focal_norm=9.),dict(k2='zero'),dict(t=1)]:
            post('calibration/cam5',dict(full,**bad),400)
        post('calibration/cam5',{k:v for k,v in full.items() if k!='cy_norm'},400)
        post('calibration/cam5',full,202)
        assert json.loads(sink.recv(4096))==dict(full,kind='calibration',id='cam5')
        post('lens/cam5',dict(t=2,fov=100,ev=14),400)
        post('lens/cam5',dict(t=3,fov=220,ev=14),400)
        post('lens/cam5',dict(t=3,fov=115,ev=14),202)
        assert json.loads(sink.recv(4096))['fov']==115
        post('calibration/cam5',dict(full,t=3),400)
        noise=dict(t=1,electrons=800,read_e=2.4,seed=7)
        response=dict(t=1,sigma_center_px=.33,sigma_rim_px=1.6,falloff_ev=2.,fringe_px=-2)
        post('response/cam2',response,202)
        assert json.loads(sink.recv(4096))==dict(response,id='cam2',kind='response')
        post('response/cam2',response,400)
        for bad in [dict(falloff_ev=-1),dict(fringe_px=2.01),dict(sigma_center_px=True),
                    dict(sigma_rim_px=1.601),dict(sigma_center_px=-.01),dict(unexpected=1)]:
            post('response/cam2',dict(response,t=2,**bad),400)
        assert next(x for x in optics_mcp.tools if x['name']=='set_response')['inputSchema']['properties']['fringe_px']['minimum']==-2
        post('noise/cam2',noise,202)
        assert json.loads(sink.recv(4096))==dict(noise,id='cam2',kind='noise')
        post('noise/cam2',noise,400)
        for bad in [dict(electrons=0),dict(electrons=63),dict(read_e=-1),dict(seed=.5),dict(seed=True),dict(seed=2**31)]:
            post('noise/cam2',dict(noise,t=2,**bad),400)
        post('replay/fleet',dict(t=1,seconds=20,rate=3),202)
        assert json.loads(sink.recv(4096))==dict(id='fleet',kind='replay',t=1,seconds=20,rate=3)
        assert not bridge.hub.align_reports(1,1)
        post('report/C172P',dict(p,t=.25),202)
        assert not bridge.hub.align_reports(.25,-1)
        assert bridge.hub.align_reports(.25,1)=={'C172P':dict(p,t=.25)}
        bridge.hub.demo=True
        post('report/C172P',dict(p,t=.5),400)
        assert not bridge.hub.offer_demo(-1,'C172P',p)
        assert bridge.hub.offer_demo(1,'C172P',p)
        for i in range(2,518):assert bridge.hub.offer_demo(1,'C172P',dict(p,t=i))
        assert len(bridge.hub.samples['C172P'])==512 and not bridge.hub.align_reports(1,1)
        bridge.hub.demo=False
        post('replay/fleet',dict(t=2,seconds=20,rate=-1),400)
        weather=dict(t=1,sun_azimuth=43,sun_elevation=39,sun_lux=65000,fog_density=.007,sky_factor=1.25)
        post('weather/site',weather,202)
        assert json.loads(sink.recv(4096))==dict(weather,kind='weather',id='site')
        clouds=dict(t=1,coverage=.4,density=.7,base_m=1300,thickness_m=2200)
        post('clouds/site',clouds,202)
        assert json.loads(sink.recv(4096))==dict(clouds,kind='clouds',id='site')
        for field,value in [('density',0),('coverage',1.01),('base_m',-4),('thickness_m',False)]:
            post('clouds/site',{**clouds,field:value,'t':2},400)
        twilight=dict(weather,t=2,sun_elevation=0,sun_lux=0)
        post('weather/site',twilight,202)
        assert json.loads(sink.recv(4096))==dict(twilight,kind='weather',id='site')
        for field,value in [('sun_elevation',-91),('sun_lux',float('inf')),('fog_density',-.1),('sky_factor',True)]:
            post('weather/site',{**weather,field:value,'t':3},400)
        # A bad final member must never leak a good first pose, even into the cache.
        plane=dict(kind='truth',id='C172P',lon=-81.05,lat=29.18,h=15,pitch=1,heading=30,roll=-8)
        eye=dict(kind='camera',id='cam0',heading=25,pitch=0,roll=0,forward=0,right=0,up=0)
        group=dict(t=3,items=[eye,plane])
        old=bridge.hub.cache.copy()
        for bad in [[],[eye]*13,[None],[eye,eye],[eye,dict(plane,kind='report')],
                    [eye,dict(plane,t=4)],[eye,dict(plane,h=False)],[eye,dict(plane,id='invalid')],
                    [eye,dict(plane,lat=110)],[eye,dict(plane,extra=5)]]:
            post('poses/scene',dict(group,items=bad),400)
        post('poses/scene',dict(group,t=1),400)
        post('poses/scene',dict(group,t=True),400)
        post('poses/fleet',group,400)
        assert old==bridge.hub.cache
        post('poses/scene',group,202)
        assert json.loads(sink.recv(4096))==dict(group,kind='poses',id='scene')
        post('poses/scene',group,400)
        post('truth/C172P',dict(a,t=3),400)
        assert bridge.hub.cache['truth','C172P']==dict(plane,t=3)
        assert bridge.hub.cache['camera','cam0']==dict(eye,t=3)
        assert bridge.hub.cache['report','C172P']==old['report','C172P']
        item=next(x for x in optics_mcp.tools if x['name']=='set_poses')
        assert len(item['inputSchema']['properties']['items']['items']['oneOf'])==3
        connection=optics_mcp.http.client.HTTPConnection
        with patch('optics_mcp.http.client.HTTPConnection',lambda *args,**kwargs:connection(*service.server_address,timeout=2)):
            fmt=next(x for x in optics_mcp.tools if x['name']=='set_format')['inputSchema']
            spec=dict(t=4,id='cam2',projection=3,fit=1,aspect=1.0,fov=180)
            assert set(fmt['required'])==set(spec)
            assert all(fmt['properties'][k]['type']=='integer' for k in ('projection','fit'))
            assert optics_mcp.call('set_format',spec.copy())==dict(spec,kind='format')
            assert json.loads(sink.recv(4096))==dict(spec,kind='format')
            post('format/cam2',dict(t=5,projection=1,fit=0,aspect=1,fov=90),400)
            caltool=next(x for x in optics_mcp.tools if x['name']=='set_calibration')
            assert set(caltool['inputSchema']['required'])=={'id',*full}
            assert optics_mcp.call('set_calibration',dict(full,t=4,id='cam5'))==dict(full,t=4,id='cam5',kind='calibration')
            assert json.loads(sink.recv(4096))==dict(full,t=4,id='cam5',kind='calibration')
            assert optics_mcp.call('set_poses',dict(group,t=4))==dict(group,t=4,id='scene',kind='poses')
        assert json.loads(sink.recv(4096))==dict(group,t=4,kind='poses',id='scene')
        import ring_control
        s=dict(t=50,fields=[135,135,160,160,190,190],phase=10,pitch=25,
               radius_m=.12,ev=14,projection='equidistant')
        expected=dict(ring_control.recipe(s),kind='layout',id='rig')
        with patch('optics_mcp.http.client.HTTPConnection',lambda *args,**kwargs:connection(*service.server_address,timeout=2)):
            assert optics_mcp.call('set_ring',s)==expected
        assert json.loads(sink.recv(4096))==expected
        post('ring/rig',s,400)
        post('ring/rig',dict(s,t=51,fields=s['fields'][:-1]),400)
        post('layout/rig',dict(ring_control.recipe(s),t=51),202)
        assert json.loads(sink.recv(4096))==dict(expected,t=51)
        post('poses/scene',dict(group,t=51),400)
        post('calibration/cam5',dict(full,t=51),400)
        import airport_layout
        for stamp,name in enumerate(airport_layout.names,52):
            command=dict(t=stamp,preset=name,height_m=6)
            target=dict(airport_layout.design(name,6,stamp),kind='layout',id='rig')
            with patch('optics_mcp.http.client.HTTPConnection',lambda *args,**kwargs:connection(*service.server_address,timeout=2)):
                assert optics_mcp.call('set_airport_layout',command)==target
            assert json.loads(sink.recv(4096))==target
        for key in ['bad-name',3,None]:
            packet=dict(method='tools/call',params=dict(name='set_airport_layout',arguments=dict(t=70,preset=key,height_m=6)))
            assert optics_mcp.dispatch(packet)['isError']
        try:sink.recv(4096)
        except socket.timeout:pass
        else:raise AssertionError('unexpected pose packet')
    http.close();service.shutdown()
print('PASS: independent reports, ordered telemetry, camera and rig control, atomic HTTP and MCP scene poses')
