"""Select a full six-eye configuration in one local transaction."""
import argparse,http.client,json,math,time
from optical_calibration import preset,profiles,fields
from fisheye_layout import angles,commands

pose_keys=('heading','pitch','roll','forward','right','up')
optical_keys=tuple(k for k in fields if k!='t')
def require_number(x,low,high):
    if type(x) not in (int,float) or not low<=x<=high:raise ValueError('out of range')
    return x

def recipe(params):
    expected={'t','fields','phase','pitch','radius_m','ev','projection'}
    if not isinstance(params,dict) or set(params)!=expected:raise ValueError('expected '+', '.join(sorted(expected)))
    t=require_number(params['t'],0,1e11)
    phase=require_number(params['phase'],-180,180)
    pitch=require_number(params['pitch'],-90,90)
    radius=require_number(params['radius_m'],0,.25)
    ev=require_number(params['ev'],0,24)
    fovs=params['fields']
    if not isinstance(fovs,list) or len(fovs)!=6:raise ValueError('six field angles required')
    models=[preset(params['projection'],require_number(fov,30,240),t,ev) for fov in fovs]
    rows=[]
    for j,(_,sensor,pose) in enumerate(commands(pitch=pitch,yaw=phase,radius=radius,t=t)):
        if sensor!='cam'+str(j):raise ValueError('invalid camera order')
        row=dict(pose,**{k:models[j][k] for k in optical_keys})
        row.pop('t')
        rows.append(row)
    return dict(t=t,cameras=rows)

def packet(obj,validate):
    if not isinstance(obj,dict) or set(obj)!={'t','cameras'}:raise ValueError('expected t and cameras')
    t=obj['t']
    if not isinstance(obj['cameras'],list) or len(obj['cameras'])!=6:raise ValueError('expected six eyes')
    members={}
    for i,row in enumerate(obj['cameras']):
        if not isinstance(row,dict) or set(row)!=set(pose_keys+optical_keys):raise ValueError('incomplete camera model')
        key='cam'+str(i)
        for kind,keys in [('camera',pose_keys),('calibration',optical_keys)]:
            members[kind,key]=validate(kind,key,dict(t=t,**{k:row[k] for k in keys}))
    msg=dict(kind='layout',id='rig',t=t,cameras=[dict(row) for row in obj['cameras']])
    data=json.dumps(msg,separators=(',',':'),allow_nan=False).encode()
    if len(data)>4096:raise ValueError('layout exceeds one local packet')
    return msg,data,members

def push(hub,obj,validate):
    msg,data,members=packet(obj,validate)
    with hub.lock:
        for channel in [('layout','rig'),*members,*(('lens','cam'+str(k)) for k in range(6))]:
            if hub.cache.get(channel,{}).get('t',-1)>=msg['t']:
                raise ValueError('stale layout relative to '+channel[0]+' '+channel[1])
        hub.sock.sendto(data,('127.0.0.1',49008))
        hub.cache.update(members)
        hub.cache['layout','rig']=msg
        hub.history.append(msg)
    return msg

def request(path,body=None):
    conn=http.client.HTTPConnection('127.0.0.1',49009,timeout=3.)
    try:
        if body is None:conn.request('GET','/v1/'+path)
        else:conn.request('POST','/v1/'+path,json.dumps(body),{'Content-Type':'application/json'})
        resp=conn.getresponse()
        result=json.loads(resp.read())
        if resp.status>=400:raise ValueError(result['error'])
        return result
    finally:conn.close()

def next_stamp(state):
    newest=max((q['t'] for q in state['last_received'] if q['kind'] in ('camera','lens','layout','calibration')),default=-1.)
    return require_number(newest+1,0,1e11)

def apply(params,timeout=8):
    if params.get('t') is None:params=dict(params,t=next_stamp(request('state')))
    expected=recipe(params)
    request('ring/rig',params)
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        observed=request('vision/calibration')['calibration']
        stamp=observed.get('layout_stamp',-1)
        if stamp>expected['t']:raise ValueError('superseded by another layout')
        if stamp==expected['t']:
            for i,v in enumerate(expected['cameras']):
                cam=observed['cameras']['cam'+str(i)]
                for key in ('fov','ev'):
                    if not math.isclose(cam[key],v[key],abs_tol=.0001):raise ValueError('optics changed')
                if any(abs(cam['k'][k]-v['k'+str(k+1)])>1e-6 for k in range(4)):
                    raise ValueError('projection changed')
            return observed
        time.sleep(.04)
    raise TimeoutError('no matching frame. Check the current scene and camera clocks')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fov',required=True,type=angles,help='one angle or six comma-separated values')
    p.add_argument('--pitch',type=float,required=True)
    p.add_argument('--phase',type=float,default=0.)
    p.add_argument('--radius',type=float,default=0.)
    p.add_argument('--ev',type=float,default=14.)
    p.add_argument('--projection',choices=profiles,default='equidistant')
    p.add_argument('--t',type=float)
    p.add_argument('--preview',action='store_true',help='Print a UDP message without sending')
    a=p.parse_args()
    try:
        params=dict(t=a.t,fields=list(a.fov),pitch=a.pitch,phase=a.phase,radius_m=a.radius,ev=a.ev,projection=a.projection)
        if a.preview:
            from bridge import validate
            print(packet(recipe(dict(params,t=a.t if a.t is not None else 1)),validate)[1].decode())
        else:
            state=apply(params)
            print('Frame',state['frame'],'layout',state['layout_stamp'],'fields',[v['fov'] for v in state['cameras'].values()])
    except (ValueError,OSError) as e:p.error(str(e))
if __name__=='__main__':main()
