"""Drive the actual offscreen game through loopback and check full-frame layout changes."""
from range_run import launch_capture,save_crop,bridge
from types import SimpleNamespace
from sitegeo import ROOT,read_json,save_json,np
from optics import axes,Lens
from optical_calibration import coefficients
from live_vision import Vision
from frame_client import Camera
from ring_control import recipe,packet,request,apply
from unittest.mock import patch
import optics_mcp,threading,http.client,socket,json,time,zlib
from copy import deepcopy
import sys

out=ROOT/'Results/Layout'
study=dict(Initial=(135,25,.12,0),Wide=(190,12,.12,0),
           Mixed=([75,145,146,160,135,40],18,.08,20),Shared=(160,12,0,-15),
           Return=(135,25,.12,0))
def spec(t,name):
    fov,pitch,r,phase=study[name]
    return dict(t=t,fields=fov if isinstance(fov,list) else [fov]*6,pitch=pitch,phase=phase,
            radius_m=r,ev=14,projection='equisolid' if name=='Shared' else 'equidistant')

def validate(m,s):
    assert m['loaded_percent']==100 and m['settled']
    assert m['layout_stamp']==s['t']
    assert 'aircraft' not in m and 'poses' not in m
    rig=read_json('Data/rig.json')
    center=Lens(rig,rig['cameras'][0]).eye
    rows=recipe(s)['cameras']
    errors=[]
    for j,model in enumerate(rows):
        actual=m['cameras']['cam'+str(j)]
        h=rig['heading_deg']+s['phase']+60*j
        err=np.linalg.norm(center+s['radius_m']*axes(h)[0]-actual['enu'])
        assert err<.0001
        errors.append(float(err))
        R=np.asarray([actual[k] for k in ('forward','right','up')])
        np.testing.assert_allclose(R,axes(h,s['pitch']),atol=1.e-6)
        assert actual['fov']==model['fov'] and actual['ev']==model['ev']
        np.testing.assert_allclose(actual['k'],coefficients(model),atol=1.e-8)
        assert actual['direct']==(model['fov']<=145)==actual['cached_detail']
    return max(errors)

def malformed(hub,t):
    obj=recipe(spec(t,'Shared'))
    msg,_,_=packet(obj,bridge.validate)
    rows=[]
    for field,value in [('k1',-2),('pitch',90.01),('heading',True),('fov',29),('up',10.1),
                        ('cx_norm',1.1),('ev',-1),('unused',.2)]:
        q=deepcopy(msg)
        q['cameras'][-1][field]=value
        rows.append(q)
    rows.extend([dict(msg,cameras=msg['cameras'][:5]),dict(msg,t=t-1)])
    for item in rows:
        hub.sock.sendto(json.dumps(item).encode(),('127.0.0.1',49008))
    return len(rows)

def collect(sub,model,folder,noise):
    hub=bridge.hub
    first=sub.read(70)
    assert first.meta['accepted']==0 and first.meta['settled']
    hub.push('replay','fleet',dict(t=1,seconds=449,rate=0))
    server=bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler)
    port=server.server_port
    server_thread=threading.Thread(target=server.serve_forever,daemon=True)
    server_thread.start()
    vision=hub.vision=Vision(hub,bridge.fleet,model=model,paired_motion=True,compact=True)
    vision.start(sub=sub)
    rows=[];stills={};offsets=[];ages=[];checks=0;rejected=0
    connections=http.client.HTTPConnection
    try:
        with Camera('atlas',port) as cam,patch('http.client.HTTPConnection',lambda *a,**kw:connections('127.0.0.1',port,timeout=4)):
            def get():
                nonlocal checks
                for _ in range(8):
                    try:h,pix=cam.read(1000)
                    except (RuntimeError,TimeoutError):
                        time.sleep(.1)
                        continue
                    m=h['calibration']
                    stamp=m.get('layout_stamp',0)
                    if stamp>0:
                        assert stamp<=len(study)
                        offsets.append(validate(m,spec(stamp,list(study)[int(stamp)-1])))
                        assert m['time_s']==449 and m['accepted']==stamp+1
                        checks+=1
                    return h,pix
                raise TimeoutError('no camera data')
            get()
            for stamp,name in enumerate(study,1):
                s=spec(stamp,name)
                before=time.perf_counter()
                if name=='Initial':
                    result=apply(s)
                    validate(result,s)
                elif name=='Mixed':
                    optics_mcp.call('set_ring',s.copy())
                elif name=='Return':
                    request('layout/rig',recipe(s))
                else:request('ring/rig',s)
                result=None
                for _ in range(15):
                    h,pix=get()
                    if h['calibration'].get('layout_stamp',0)!=stamp:continue
                    result=(h,pix)
                    break
                assert result
                elapsed=time.perf_counter()-before
                h,pix=result
                rows.append(dict(name=name,spec=s,latency_ms=1000*elapsed,epoch=h['vision']['epoch'],
                    serial=cam.serial,crc=zlib.crc32(pix),calibration=h['calibration']))
                for _ in range(3):
                    h,pix=get()
                    ages.append(1000*(time.perf_counter()-h['vision']['captured']))
                    assert h['calibration']['layout_stamp']==stamp
                stills[name]=pix
                rows[-1]['stable_crc']=zlib.crc32(pix)
                if name=='Initial':
                    rejected=malformed(hub,stamp+1)
                    for _ in range(12):
                        h,pix=get()
                        assert h['calibration']['layout_stamp']==stamp
                        if h['calibration']['rejected']==rejected:break
                    assert h['calibration']['rejected']==rejected
                    try:request('ring/rig',s)
                    except ValueError:pass
                    else:raise AssertionError('accepted stale HTTP layout')
                print(name,cam.serial,round(1000*elapsed),flush=True)
            assert all(b['epoch']>a['epoch'] for a,b in zip(rows,rows[1:]))
            assert len(set(row['stable_crc'] for row in rows[:-1]))==4
    finally:
        vision.close()
        server.shutdown()
        server.server_close()
    for name,pixels in stills.items():save_crop(folder/(name+'.png'),pixels)
    delta=np.abs(stills['Initial'].astype('i2')-stills['Return'])
    return dict(updates=rows,rejected=rejected,inspected=checks,maximum_offset_error_m=max(offsets),
                return_mean=float(delta.mean()),return_max=int(delta.max()),latency_ms=np.percentile(ages,[50,95]).tolist())

if __name__=='__main__':
    out.mkdir(exist_ok=True)
    args=SimpleNamespace(label='layout',edge=1024,cube=1024,electrons=0,scenic=True,parked=True,
            airline=True,planar=True,layered=True,multi=True)
    launch_capture(out,args,{},collect,32)
