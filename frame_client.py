"""Consume one local synchronized sensor or the atlas from the optical lab."""
import argparse,http.client,json,struct,time
import numpy as np
from frame_api import TYPE,LIMIT,KEYS,CAMERAS

def unpack(data,key):
    if len(data)<4:raise ValueError('missing header')
    size=struct.unpack_from('<I',data)[0]
    if size>LIMIT or len(data)<size+4:raise ValueError('bad metadata length')
    header=json.loads(data[4:4+size])
    if header['format']!='KDAB-BGR/1' or header['selection']!=key:raise ValueError('unexpected sample')
    cal,r=header['calibration'],header['vision']
    if any(cal[k]!=r[k] for k in ('time_s','frame','edge','seek_stamp')) or set(cal['cameras'])!=CAMERAS:
        raise ValueError('sample calibration does not match frame')
    n=cal['edge']
    if type(n)!=int or not 256<=n<=1536:raise ValueError('invalid edge')
    shape=[n*2,n*3,3] if key=='atlas' else [n,n,3]
    if header['shape']!=shape or len(data)!=4+size+int(np.prod(shape)):raise ValueError('invalid pixel data')
    return header,np.frombuffer(data,offset=4+size,dtype=np.uint8).reshape(shape)

class Camera:
    def __init__(self,key='cam0',port=49009):
        if key not in KEYS:raise ValueError('expected cam0..cam5 or atlas')
        self.key=key
        self.serial=0
        self.http=http.client.HTTPConnection('127.0.0.1',port,timeout=3.)
    def __enter__(self):return self
    def __exit__(self,*_):self.http.close()
    def read(self,wait_ms=500):
        if type(wait_ms)!=int or not 0<=wait_ms<=1000:raise ValueError('invalid timeout')
        self.http.request('GET',f'/v1/vision/{self.key}.raw?after={self.serial}&wait_ms={wait_ms}')
        response=self.http.getresponse()
        if response.status==204:
            response.read()
            raise TimeoutError('no newer frame available')
        if response.status!=200:
            msg=response.read(4096)
            raise RuntimeError(f'camera HTTP {response.status} {msg!r}')
        length=int(response.getheader('Content-Length','0'))
        if not 4<=length<=LIMIT+4+1536*1536*18 or response.getheader('Content-Type')!=TYPE:
            self.http.close()
            raise ValueError('bad sample envelope')
        header,pixels=unpack(response.read(),self.key)
        r=header['vision']
        if r['serial']<=self.serial or r['serial']!=int(response.getheader('X-Optics-Serial')) or r['frame']!=int(response.getheader('X-Optics-Frame')):
            raise ValueError('repeated or mismatched frame')
        self.serial=r['serial']
        return header,pixels
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('key',choices=sorted(KEYS))
    p.add_argument('--count',type=int,default=12)
    args=p.parse_args()
    if not 1<=args.count<=10000:p.error('count from 1 to 10000')
    with Camera(args.key) as cam:
        for _ in range(args.count):
            try:header,pixels=cam.read()
            except TimeoutError:continue
            v=header['vision']
            print(cam.serial,v['frame'],round(v['time_s'],5),v['phase'],pixels.shape,len(v['objects']),round(1000*(time.perf_counter()-v['captured']),1),'ms')
