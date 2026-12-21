"""Loopback image and observation transaction. Bounded, nonblocking for vision.

Wire format KDAB-BGR/1
    uint32 little endian metadata byte count
    UTF-8 JSON
    tightly packed uint8 BGR pixels in image order
Only the transport holds an old frame while a client reads. No server queue.
"""
import json,struct,time,threading,re
import numpy as np
from urllib.parse import parse_qsl

TYPE='application/vnd.kdab.bgr8'
LIMIT=2**20
WRITERS=threading.BoundedSemaphore(3)
CAMERAS={'cam'+str(i) for i in range(6)}
KEYS=CAMERAS|{'atlas'}
FIELDS=('weather','frame','accepted','rejected','rate','running','settled','seek_stamp',
    'time_s','edge','cube','grid','shutter_ms','shutter_samples','loaded_percent','layered','cameras','pose_time_s','layout_stamp')
def select_meta(meta):
    return {k:meta[k] for k in FIELDS if k in meta}
def arguments(query):
    params=dict()
    for key,value in parse_qsl(query,keep_blank_values=True,strict_parsing=True,max_num_fields=2):
        if key not in ('after','wait_ms') or key in params or not re.fullmatch('[0-9]{1,18}',value):
            raise ValueError('expected an unsigned serial and wait_ms')
        params[key]=int(value)
    if params.get('wait_ms',0)>1000:raise ValueError('wait_ms exceeds 1000')
    return params.get('after',0),params.get('wait_ms',0)*.001

def sample(vision,after,wait):
    with vision.ready:
        def changed():
            return vision.status in ('ended','error') or (vision.latest is not None and vision.latest['serial']>after)
        if not changed() and wait:vision.ready.wait_for(changed,timeout=wait)
        if vision.status!='running' or vision.latest is None:
            raise RuntimeError('no running camera stream')
        result=vision.latest
        age=time.perf_counter()-result['captured']
        if age>1:raise RuntimeError('stale camera stream')
        if result['serial']<after:raise ValueError('future serial or previous session')
        if result['serial']==after:return None
        return result,vision.capture,vision.image,age*1000

def transmit(handler,key,data):
    result,cal,atlas,age=data
    n=cal['edge']
    if key=='atlas':pixels=atlas
    else:
        i=int(key[-1]);x=i%3*n;y=i//3*n
        pixels=atlas[y:y+n,x:x+n]
    # Do not encode, write or wait on the network with the vision lock held.
    pixels=np.ascontiguousarray(pixels)
    record=dict(format='KDAB-BGR/1',selection=key,shape=list(pixels.shape),age_at_selection_ms=age,
        calibration=cal,vision=result)
    meta=json.dumps(record,separators=(',',':'),allow_nan=False).encode('utf8')
    if len(meta)>LIMIT:return handler.reply(500,{'error':'frame metadata too large'})
    handler.send_response(200)
    handler.send_header('Content-Type',TYPE)
    handler.send_header('Content-Length',str(4+len(meta)+pixels.nbytes))
    handler.send_header('X-Optics-Frame',str(result['frame']))
    handler.send_header('X-Optics-Serial',str(result['serial']))
    handler.send_header('Cache-Control','no-store')
    handler.end_headers()
    handler.wfile.write(struct.pack('<I',len(meta))+meta)
    handler.wfile.write(memoryview(pixels).cast('B'))

def serve(handler,vision):
    if vision is None:return handler.reply(503,{'error':'vision is disabled'})
    path,_,query=handler.path.partition('?')
    key=path.removeprefix('/v1/vision/').removesuffix('.raw')
    calibration=path=='/v1/vision/calibration'
    if not calibration and (key not in KEYS or path!='/v1/vision/'+key+'.raw'):
        return handler.reply(404,{'error':'unknown sensor'})
    try:after,wait=arguments(query)
    except ValueError:return handler.reply(400,{'error':'use after=serial and wait_ms=0..1000'})
    if not WRITERS.acquire(blocking=False):return handler.reply(429,{'error':'three active sample requests'})
    original=handler.connection.gettimeout()
    try:
        handler.connection.settimeout(2)
        try:data=sample(vision,after,wait)
        except RuntimeError as e:return handler.reply(503,{'error':str(e)})
        except ValueError as e:return handler.reply(409,{'error':str(e)})
        if data is None:
            handler.send_response(204)
            handler.send_header('Cache-Control','no-store')
            handler.end_headers()
            return
        if calibration:
            result,cal,_,age=data
            return handler.reply(200,dict(serial=result['serial'],epoch=result['epoch'],age_ms=age,calibration=cal))
        transmit(handler,key,data)
    except (ConnectionError,TimeoutError):
        handler.close_connection=True
    finally:
        WRITERS.release()
        if handler.connection.fileno()!=-1:handler.connection.settimeout(original)
