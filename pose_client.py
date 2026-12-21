"""Bounded loopback example for a fresh local 'lab.py --clock poses' session.
Uses synthetic circuit positions only. The measurement feed is separate from
the scene input. The default demonstration has no discrepancy.
"""
import http.client,time,json
from contextlib import closing
from sitegeo import np,llh
from flight import Fleet
from airframe_pose import animation

def request(c,path,payload=None):
    data=None if payload is None else json.dumps(payload,separators=(',',':'),allow_nan=False)
    c.request('GET' if data is None else 'POST','/v1/'+path,data,{'Content-Type':'application/json'})
    r=c.getresponse()
    result=json.loads(r.read())
    if r.status!=(200 if data is None else 202):raise RuntimeError((path,r.status,result))
    return result

def send_pass(address,epoch,start_stamp,offset_m=0.):
    fleet=Fleet()
    rate=30
    local=8.25+np.arange(136)/rate
    paths=fleet.at(local)
    stamps=start_stamp+np.arange(len(local))/rate
    # Bracket the discontinuity explicitly. A 10 Hz interpolation interval
    # across it would leak part of the new offset into the preceding frames.
    edges=np.array([10.4-1e-6,10.4])
    edge_pos=fleet.at(edges)['A320neo'][:,:3].copy()
    edge_pos[1,0]+=offset_m
    edge_llh=llh(edge_pos)
    truth={k:llh(rows[:,:3]) for k,rows in paths.items()}
    reports={}
    for key,states in paths.items():
        p=states[:,:3].copy()
        if key=='A320neo':p[local>=10.4,0]+=offset_m
        reports[key]=llh(p)
    with closing(http.client.HTTPConnection(*address,timeout=3)) as c:
        request(c,'replay/fleet',dict(t=epoch,seconds=8.25,rate=0))
        begin=time.perf_counter()+.08
        costs=[]
        for i,t in enumerate(stamps):
            items=[]
            for key,states in paths.items():
                x,y,z=truth[key][i]
                yaw,pitch,roll=states[i,3:]
                items.append(dict(kind='truth',id=key,lon=x,lat=y,h=z,heading=yaw,pitch=pitch,roll=roll))
            time.sleep(max(0,begin+(t-start_stamp)-time.perf_counter()))
            request(c,'poses/scene',dict(t=t,items=items))
            costs.append(1000*(time.perf_counter()-begin-(t-start_stamp)))
            if i%3==0:
                if i==66:
                    for u,(x,y,z) in zip(edges,edge_llh,strict=True):
                        request(c,'report/A320neo',dict(t=start_stamp+(u-8.25),lon=x,lat=y,h=z))
                for key,points in reports.items():
                    x,y,z=points[i]
                    request(c,'report/'+key,dict(t=t,lon=x,lat=y,h=z))
            if i%5==0:
                for key,spec in fleet.info.items():
                    anim=animation(key,spec,local[i]+spec['offset'])
                    request(c,'animation/'+key,dict(t=t,gear=anim['gear'],rpm=anim['rpm']))
    return dict(sent=len(stamps),last=stamps[-1],begin=begin,lateness_p95_ms=float(np.percentile(costs,95)))

if __name__=='__main__':
    addr=('127.0.0.1',49009)
    with closing(http.client.HTTPConnection(*addr,timeout=3)) as c:
        status=request(c,'vision')
        if status['status']!='running' or status['latest']['clock']!='poses':
            raise SystemExit('Start the local lab with --clock poses and wait for the first frame.')
        if request(c,'state')['last_received']:
            raise SystemExit('Use a fresh test session with no other control clients.')
        print(send_pass(addr,1,100))
        time.sleep(.65)
        state=request(c,'observed')
        print('Last pose group',state['poses'])
        request(c,'replay/fleet',dict(t=2,seconds=12.75,rate=1))
