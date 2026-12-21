"""Small stdio MCP gateway. Only calls the local, allowlisted optics adapter."""
import sys,json,http.client
from optical_calibration import fields as intrinsic_fields
from airport_layout import names as airport_presets
from bridge import read,targets,validate,validate_poses,limits,weather_keys,cloud_keys,response_keys

def tool(name,description,fields,read_only=False):
    return {'name':name,'description':description,'inputSchema':{'type':'object','properties':fields,
        'required':list(fields),'additionalProperties':False},'annotations':{'readOnlyHint':read_only,'destructiveHint':False,'openWorldHint':False}}
tools=[tool('site_config','Read virtual lens calibration and initial aircraft states.',{},True),
       tool('vision_frame','Latest local image tracks, angular measurements, active alerts and latency.',{},True),
       tool('vision_calibration','Read the realized calibration of the most recent vision frame with frame number and serial.',{},True),
       tool('vision_alerts','Read the last 128 local discrepancy events across monitoring epochs.',{},True),
       tool('reacquire_tracks','Discard all current image locks. Only use during a new trusted interval. Supply the latest vision epoch.',{'epoch':{'type':'integer','minimum':1}}),
       tool('observed_scene','Read realized game poses, sensors, playhead and input counters directly from the running simulation.',{},True),
       tool('last_inputs','Read last received inputs from the local lab bridge. This is not an engine acknowledgement.',{},True)]
pose_types=[]
for kind,ids in targets.items():
    keys=['t','forward','right','up'] if kind=='camera' else ['t','lon','lat','h']
    if kind!='report':keys+=['heading','pitch','roll']
    if kind=='calibration':keys=intrinsic_fields
    if kind=='lens':keys=['t','fov','ev']
    if kind=='format':keys=['t','projection','fit','aspect','fov']
    if kind=='response':keys=response_keys
    if kind=='noise':keys=['t','electrons','read_e','seed']
    if kind=='replay':keys=['t','seconds','rate']
    if kind=='weather':keys=weather_keys
    if kind=='clouds':keys=cloud_keys
    if kind=='precipitation':keys=['t','rain','snow','east_mps','north_mps']
    if kind=='animation':keys=['t','gear','rpm']
    fields={'id':{'type':'string','enum':sorted(ids)}}
    for k in keys:fields[k]=dict(type='number',minimum=limits[k][0],maximum=limits[k][1])
    if kind=='noise':fields['seed']['type']='integer'
    if kind=='format':
        for field in ('projection','fit'):fields[field]['type']='integer'
    desc={'report':'Submit simulated report only. Aircraft position is unaffected.',
          'truth':'Update the aircraft in Unreal.',
          'animation':'Set instantaneous gear extension, 0 fully stowed or 1 deployed, and fan or propeller RPM. C172P requires 1. A fleet seek restores automatic motion.',
          'camera':'Set rig-relative camera pose. Heading is clockwise relative yaw. Offsets are meters.',
          'calibration':'Set one complete sensor model. cx_norm and cy_norm are center fractions, focal_norm is focal length divided by sensor width, or zero for auto. k1 through k4 are angular radial coefficients. Use a common increasing timestamp for lens and calibration.',
          'lens':'Set full circular FOV and exposure EV. Higher EV darkens the sensor.',
          'format':'Set sensor width/height ratio (aspect), FOV in degrees, projection (0 equidistant, 1 rectilinear, 2 equisolid, 3 stereographic) and fit (0 circle, 1 width, 2 diagonal). Rectilinear requires width or diagonal and at most 155 degrees.',
          'response':'Set center and rim Gaussian blur sigma in pixels, edge light loss in stops and red edge displacement in pixels. Blue displacement is the opposite. Zero all four to disable.',
          'noise':'Set electrons per unit of linear signal (64 to 1000000) and RMS read noise in electrons for this camera. Zero both to disable. Seed advances per game frame.',
          'replay':'Return all aircraft to the circuit plan at seconds. Rate 0 pauses, 1 is real time.',
          'weather':'Set daylight at the site. Solar azimuth clockwise from north, elevation above horizon, direct illuminance in lux, Unreal fog density and skylight multiplier.',
          'clouds':'Set the volumetric cloud layer in Unreal. Base altitude and thickness in meters. Coverage and density are synthetic material parameters. Zero coverage clears the layer.',
          'precipitation':'Set foreground rain and snow strengths from 0 to 1 and eastward and northward particle wind components in m/s on the six Unreal sensors.',
          'rig':'Move the common observatory rig.'}[kind]
    tools.append(tool('set_'+kind,desc+' Use increasing t in seconds, angles in degrees and h in ellipsoidal meters.',fields))
    if kind in ('truth','camera','rig'):
        row={k:v for k,v in fields.items() if k!='t'}
        row['kind']={'type':'string','const':kind}
        pose_types.append(tool('', '',row)['inputSchema'])
tools.append(tool('set_poses','Submit one synchronized scene update. Use a common increasing timestamp in seconds and unique IDs. Reports are separate.',
    {'t':dict(type='number',minimum=0,maximum=1e11),
     'items':dict(type='array',minItems=1,maxItems=12,items={'oneOf':pose_types})}))
tools.append(tool('set_ring','Reposition and calibrate all six eyes in a single local update. Supply six full fields from cam0 through cam5. Use an increasing t newer than all lens and camera stamps. Angles in degrees.',
    {'t':dict(type='number',minimum=0,maximum=1e11),
     'fields':dict(type='array',minItems=6,maxItems=6,items=dict(type='number',minimum=30,maximum=240)),
     'phase':dict(type='number',minimum=-180,maximum=180),
     'pitch':dict(type='number',minimum=-90,maximum=90),
     'radius_m':dict(type='number',minimum=0,maximum=.25),
     'ev':dict(type='number',minimum=0,maximum=24),
     'projection':dict(type='string',enum=['equidistant','equisolid','stereographic','orthographic'])}))
tools.append(tool('set_airport_layout','Send a local six-lens KDAB preset. Use --rooftop --roof-layout ring for dedicated narrow renders. Height is relative to the estimated roof with the default rig pose. Use an increasing timestamp newer than all camera and lens updates. Check vision_calibration for acknowledgement.',
    {'t':dict(type='number',minimum=0,maximum=1e11),
     'preset':dict(type='string',enum=list(airport_presets)),
     'height_m':dict(type='number',minimum=.5,maximum=10)}))
def call(name,params):
    if name=='site_config':return dict(rig=read('rig.json'),scene=read('scene.json'),circuits=read('circuits.json'))
    conn=http.client.HTTPConnection('127.0.0.1',49009,timeout=2)
    try:
        if name=='last_inputs':conn.request('GET','/v1/state')
        elif name=='vision_frame':conn.request('GET','/v1/vision')
        elif name=='vision_calibration':conn.request('GET','/v1/vision/calibration')
        elif name=='vision_alerts':conn.request('GET','/v1/vision/alerts')
        elif name=='reacquire_tracks':
            conn.request('POST','/v1/vision/reacquire',json.dumps(params),{'Content-Type':'application/json'})
        elif name=='set_airport_layout':
            from airport_layout import design
            if set(params)!={'t','preset','height_m'}:raise ValueError('supply t, preset, height_m')
            transaction=design(params['preset'],params['height_m'],params['t'])
            conn.request('POST','/v1/layout/rig',json.dumps(transaction,separators=(',',':')),{'Content-Type':'application/json'})
        elif name=='set_ring':
            from ring_control import recipe
            recipe(params)
            conn.request('POST','/v1/ring/rig',json.dumps(params,separators=(',',':')),{'Content-Type':'application/json'})
        elif name=='set_poses':
            validate_poses(params)
            conn.request('POST','/v1/poses/scene',json.dumps(params,separators=(',',':')),{'Content-Type':'application/json'})
        elif name=='observed_scene':conn.request('GET','/v1/observed')
        else:
            kind=name.removeprefix('set_')
            key=params.pop('id')
            validate(kind,key,params)
            conn.request('POST',f'/v1/{kind}/{key}',json.dumps(params),{'Content-Type':'application/json'})
        response=conn.getresponse()
        body=json.loads(response.read())
        if response.status>=400:raise ValueError(body['error'])
        return body
    finally:conn.close()
def dispatch(m):
    method=m['method']
    if method=='initialize':
        return dict(protocolVersion='2025-06-18',capabilities={'tools':{'listChanged':False}},serverInfo=dict(name='kdab-optics',version='0.1.0'))
    if method=='ping':return {}
    if method=='tools/list':return {'tools':tools}
    if method!='tools/call':raise LookupError()
    params=m['params'];name=params['name']
    if name not in {tool['name'] for tool in tools}:raise ValueError('Unknown tool')
    try:
        value=call(name,dict(params.get('arguments',{})))
        return dict(content=[dict(type='text',text=json.dumps(value))],isError=False)
    except (KeyError,ValueError,TypeError,OSError,http.client.HTTPException) as e:
        return dict(content=[dict(type='text',text=str(e))],isError=True)
if __name__=='__main__':
    for raw in sys.stdin.buffer:
        out=dict(jsonrpc='2.0',id=None)
        try:
            m=json.loads(raw)
            if not isinstance(m,dict) or m.get('jsonrpc')!='2.0':raise ValueError()
            if 'id' not in m:continue
            out['id']=m['id']
            out['result']=dispatch(m)
        except json.JSONDecodeError:out['error']=dict(code=-32700,message='Parse error')
        except (ValueError,TypeError,KeyError):out['error']=dict(code=-32602,message='Invalid request parameters')
        except LookupError:out['error']=dict(code=-32601,message='Method not found')
        print(json.dumps(out),flush=True)
