"""Paired end-to-end local tests through the HTTP and GPU frame interfaces.
Synthetic report data is confined to the adapter. Production vision has no
access to this test's trajectory generator. No actual sensor or radio traffic.
"""
from verify_stream import launch,oracle,pct,tag
from sitegeo import ROOT,np,save_json,llh
from flight import Fleet
from live_vision import Vision
import bridge,threading,time,json,http.client,cv2,argparse
import optics_mcp
from unittest.mock import patch
from proposals import Classifier
from contextlib import closing

def exercise(model,sub,log,stem,edge,hz,layered,electrons=0):
    paired,f=oracle(sub,log,edge)
    assert 'aircraft' not in f.meta
    sub.latest=True
    service=bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler)
    thread=threading.Thread(target=service.serve_forever,daemon=True)
    thread.start()
    hub=bridge.hub
    analysis=hub.vision=Vision(hub,bridge.fleet,model=model)
    analysis.start(sub=sub)
    real=http.client.HTTPConnection
    h=real(*service.server_address,timeout=1.5)
    def api(path,body=None):
        h.request('POST' if body else 'GET','/v1/'+path,json.dumps(body) if body else None,{'Content-Type':'application/json'})
        response=h.getresponse()
        data=response.read()
        assert response.status==(202 if body else 200),(response.status,data[:200])
        if path.endswith('.png'):
            assert response.getheader('Content-Type')=='image/png'
            return int(response.getheader('X-Optics-Frame')),cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
        return json.loads(data)
    result=dict(oracle=paired,edge=edge,hz=hz,layered=layered,electrons=electrons)
    try:
        if electrons:
            for i in range(6):
                api(f'noise/cam{i}',dict(t=1,electrons=electrons,read_e=3,seed=855+i))
            actual=api('observed')
            assert all(l['electrons']==electrons for l in actual['cameras'].values())
        # Build the bounded local report feeds ahead of the comparison.
        # Identical for 2.15 s. Only the A320 report changes on the second pass.
        start=8.25
        onset=10.4
        times=np.sort(np.r_[np.round(np.arange(8.20,12.96,.05),2),onset-1.e-6])
        plans=Fleet().at(times)
        histories={}
        for seek,label in [(1,'nominal'),(2,'discrepancy'),(3,'missing')]:
            reports={}
            for name,samples in plans.items():
                pos=samples[:,:3].copy()
                if seek==2 and name=='A320neo':pos[times>=onset,0]+=40.
                reports[name]=llh(pos)
            api('replay/fleet',dict(t=seek,seconds=start,rate=1))
            k=0
            begin=time.perf_counter()
            last=-1
            history=[]
            # Submit the next few samples through the same report endpoint used by
            # a local playback client. Never issue any aircraft truth commands.
            while time.perf_counter()-begin<6.5:
                while k<len(times) and times[k]<=start+time.perf_counter()-begin+.35:
                    for name,path in reports.items():
                        if seek==3 and name=='A320neo' and times[k]>=onset:continue
                        lon,lat,height=path[k]
                        api('report/'+name,dict(t=times[k],lon=lon,lat=lat,h=height))
                    k+=1
                data=api('vision')
                assert data['error'] is None,data
                row=data['latest']
                if row and row['seek_stamp']==seek and row['serial']>last:
                    last=row['serial']
                    history.append(row)
                    if row['t']>=(11.25 if seek==3 else 12.4):break
                time.sleep(.005)
            assert history and history[-1]['t']>=(11.25 if seek==3 else 12.4),(len(history),data)
            histories[label]=history
            relevant=[q for q in history if q['phase']=='monitoring' and q['t']>=onset]
            observed=[q for q in relevant if q['tracks']['A320neo']['state']=='measured']
            active=[q for q in relevant if 'A320neo' in q['alerts']]
            result[label]=dict(samples=len(history),monitored=len(relevant),measured=len(observed),
                active=len(active),earliest_active=active[0]['t'] if active else None,
                scheduled_times=k,latency_ms=pct([q['latency_ms'] for q in history if q['phase']=='monitoring']) if relevant else None,
                missing_reports=sum('A320neo' not in q.get('reports',[]) for q in relevant),
                filtered_views=sum(len(q.get('filtered_lenses',[])) for q in history),
                withheld_views=sum(len(q.get('withheld_lenses',[])) for q in history),
                residual_deg=pct([q['tracks']['A320neo']['angle_deg'] for q in observed]) if observed else None,
                phases=sorted({q['phase'] for q in history}))
            print(label,result[label],flush=True)
        events=api('vision/alerts')['events']
        result['events']=events
        events_for_target=[e for e in events if e['id']=='A320neo' and e['seek_stamp']==2 and e['kind']=='angular_disagreement']
        result['first_event_after_onset_s']=events_for_target[0]['t']-onset if events_for_target else None
        result['first_event_available_s']=result['first_event_after_onset_s']+events_for_target[0]['latency_ms']/1000 if events_for_target else None
        # Local MCP handler routes to this test's ephemeral loopback port only.
        with patch.object(optics_mcp.http.client,'HTTPConnection',lambda *a,**kw:real(*service.server_address,timeout=2)):
            assert optics_mcp.call('vision_frame',{})['latest']['seek_stamp']==3
            assert set(e['serial'] for e in events)<=set(e['serial'] for e in optics_mcp.call('vision_alerts',{})['events'])
        frame,img=api('vision/cam0.png')
        assert img.shape==(edge,edge,3) and img.std()>25
        result['png_frame']=frame
        cv2.imencode('.png',img)[1].tofile(stem.with_suffix('.png'))
        # Set the camera while motion is live. The old tracker and its alarms must expire.
        api('lens/cam1',dict(t=1,ev=15,fov=122))
        deadline=time.perf_counter()+1.4
        while time.perf_counter()<deadline:
            cut=api('vision')['latest']
            if cut['epoch']!=histories['missing'][-1]['epoch']:break
            time.sleep(.012)
        assert cut['phase']=='warming' and not cut['alerts'] and not cut['tracks'],cut['phase']
        result['cut_reset']=True
        with patch.object(optics_mcp.http.client,'HTTPConnection',lambda *a,**kw:real(*service.server_address,timeout=2)):
            requested=optics_mcp.call('reacquire_tracks',{'epoch':cut['epoch']})
            assert requested['requested_epoch']==cut['epoch']
        deadline=time.perf_counter()+1.
        while time.perf_counter()<deadline:
            fresh=api('vision')['latest']
            if fresh['epoch']>cut['epoch']:break
            time.sleep(.01)
        assert fresh['epoch']==cut['epoch']+1 and fresh['phase']=='warming'
        assert fresh['seek_stamp']==3 and fresh['last_reset']=='operator requested fresh association'
        assert not fresh['tracks'] and not fresh['alerts']
        assert api('vision/alerts')['events']==events
        result['operator_reset']=True
        save_json(stem.with_suffix('.history.json'),histories)
        save_json(stem.with_suffix('.json'),result)
        print('target event delay',result['first_event_after_onset_s'],'events',events,flush=True)
    finally:
        analysis.close()
        h.close()
        service.shutdown()
        service.server_close()
        hub.vision=None
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--edge',type=int,choices=[768,1024],default=1024)
    p.add_argument('--hz',type=int,choices=range(10,50),default=12)
    p.add_argument('--layered',action='store_true')
    p.add_argument('--electrons',type=int,choices=[0,1150,8000],default=0)
    p.add_argument('--tag',type=tag,help='Keep this trial separate from the baseline')
    p.add_argument('--grid',type=int,choices=[1,2,3,4],default=1)
    p.add_argument('--cube',type=int,choices=[768,1024,1280,1536,2048])
    a=p.parse_args()
    model=Classifier()
    model(np.zeros((2,3,24,24),'f'))
    if a.electrons and not a.tag:p.error('keep noise tests separate with --tag')
    result=launch(a.edge,a.hz,a.layered,lambda *args:exercise(model,*args,electrons=a.electrons),prefix='vision',label=a.tag,grid=a.grid,cube=a.cube)
    assert result['nominal']['measured']>=5 and not result['nominal']['active']
    assert result['first_event_after_onset_s'] is not None and 0<=result['first_event_after_onset_s']<1.
    assert not result['missing']['active']
    assert any(e['id']=='A320neo' and e['kind']=='visual_without_report' and e['seek_stamp']==3 for e in result['events'])
