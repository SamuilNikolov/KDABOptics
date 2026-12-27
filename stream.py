"""Read-only local six-lens frame subscriber for the Windows Unreal build.

The GUI is not required. The producer must be started with -OpticsStream.
The mapping is session-local, process-specific and bounded. Only copy a frame
when both sequence markers agree. Readers never write or prevent replacement.
"""
from dataclasses import dataclass
import ctypes as ct
import json,os,struct,time,sys
import numpy as np
import cv2

HEADER=128
OFFSET=16384
MAGIC=b'KDABFR01'
SINGLE_MAGIC=b'KDABFR02'
WINDOW_MAGIC=b'KDABFR03'
@dataclass
class Frame:
    serial:int
    skipped:int
    captured:float
    published:float
    received:float
    meta:dict
    bgr:np.ndarray
    row_offset:int=0

def layout(data,pid):
    magic,w,h,stride,offset,owner,live=struct.unpack_from('<8s6I',data)
    if magic not in (MAGIC,SINGLE_MAGIC,WINDOW_MAGIC) or owner!=pid or not live:raise ValueError('not an active optics producer')
    if magic==WINDOW_MAGIC:
        if (w,h)!=(3840,2160):raise ValueError('invalid UHD aperture')
    elif magic==SINGLE_MAGIC:
        if (w,h)!=(3840,3840):raise ValueError('invalid single-eye layout')
    elif w%3 or 2*w!=3*h or not (256<=w//3<=1536 or w//3==1920):raise ValueError('invalid image dimensions')
    if offset!=OFFSET or stride!=((offset+w*h*4+63)//64)*64:raise ValueError('invalid slot boundaries')
    return w,h,stride

class MappedView:
    def __init__(self,pid):
        if sys.platform!='win32' or ct.sizeof(ct.c_void_p)!=8:raise OSError('Windows x64 required')
        if type(pid)!=int or not 1<=pid<2**32:raise ValueError('expected producer process ID')
        lib=self.lib=ct.WinDLL('kernel32',use_last_error=True)
        for name,args,result in [
            ('OpenFileMappingW',[ct.c_uint32,ct.c_int,ct.c_wchar_p],ct.c_void_p),
            ('MapViewOfFile',[ct.c_void_p,ct.c_uint32,ct.c_uint32,ct.c_uint32,ct.c_size_t],ct.c_void_p),
            ('UnmapViewOfFile',[ct.c_void_p],ct.c_int),('CloseHandle',[ct.c_void_p],ct.c_int)]:
            fn=getattr(lib,name)
            fn.argtypes=args
            fn.restype=result
        self.ptr=None
        handle=lib.OpenFileMappingW(4,False,fr'Local\KDABOpticsV1_{pid}')
        if not handle:
            if ct.get_last_error()==2:raise FileNotFoundError('no local stream for PID '+str(pid))
            raise ct.WinError(ct.get_last_error())
        try:
            header=lib.MapViewOfFile(handle,4,0,0,HEADER)
            if not header:raise ct.WinError(ct.get_last_error())
            try:w,h,stride=layout(ct.string_at(header,HEADER),pid)
            finally:lib.UnmapViewOfFile(header)
            self.size=HEADER+2*stride
            self.ptr=lib.MapViewOfFile(handle,4,0,0,self.size)
            if not self.ptr:raise ct.WinError(ct.get_last_error())
        finally:lib.CloseHandle(handle)
    def close(self):
        if self.ptr:
            self.lib.UnmapViewOfFile(self.ptr)
            self.ptr=None
    def __del__(self):
        if getattr(self,'ptr',None):self.close()

class Subscriber:
    """Select the latest frame, or the oldest surviving frame with latest=False.

    Use on one thread per instance. Delivered arrays own their pixels. No borrowed
    pointers escape into the tracker. A later connect to a different run needs a new PID.
    """
    def __init__(self,pid,latest=True):
        self.mapping=MappedView(pid)
        self.buf=(ct.c_ubyte*self.mapping.size).from_address(self.mapping.ptr)
        self.width,self.height,self.stride=layout(self.buf,pid)
        self.window=bytes(self.buf[:8])==WINDOW_MAGIC
        self.single_eye=self.window or self.width==self.height
        self.edge=self.width if self.single_eye else self.width//3
        self.latest=latest
        self.last=self.retries=self.skipped=0
        self.previous_clock=-1.
        self.previous_frame=-1
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
    def close(self):
        self.buf=None
        self.mapping.close()
    def stats(self):
        if self.buf is None:raise ValueError('reader closed')
        live,sent,lost,asked=struct.unpack_from('<IQQQ',self.buf,28)
        return dict(active=bool(live),published=sent,gpu_skips=lost,requested=asked,
                    reader_skips=self.skipped,retries=self.retries)
    def _sample(self,first_eye_only=False,top_pair_only=False):
        if self.buf is None:raise ValueError('reader closed')
        live,newest=struct.unpack_from('<IQ',self.buf,28)
        if newest<=self.last:
            if not live:raise EOFError('game stream ended')
            return None
        n=newest if self.latest else max(self.last+1,newest-1)
        slot=HEADER+(n%2)*self.stride
        seq,m,frame,stamp,pub=struct.unpack_from('<QII2d',self.buf,slot)
        if seq!=2*n:
            self.retries+=1
            return None
        if m<=0 or m>OFFSET-64:raise ValueError('invalid metadata length')
        data=ct.string_at(self.mapping.ptr+slot+64,m)
        bgra=np.frombuffer(self.buf,np.uint8,count=self.width*self.height*4,offset=slot+OFFSET).reshape(self.height,self.width,4)
        if first_eye_only and not self.single_eye:
            bgra=bgra[:self.edge,:self.edge]
        if top_pair_only:
            bgra=bgra[:self.edge,:2*self.edge]
        bgr=cv2.cvtColor(bgra,cv2.COLOR_BGRA2BGR)
        if struct.unpack_from('<Q',self.buf,slot)[0]!=seq:
            self.retries+=1
            return None
        meta=json.loads(data)
        if frame!=meta['frame'] or meta['edge']!=self.edge or frame<=self.previous_frame:
            raise ValueError('frame identity mismatch')
        if self.single_eye and (meta.get('active_sensors')!=1 or set(meta.get('cameras',{}))!={'cam0'}):
            raise ValueError('single-eye stream requires exactly camera zero')
        now=time.perf_counter()
        if not self.previous_clock<stamp<=pub<=now+.001:raise ValueError('inconsistent producer clock')
        gap=n-self.last-1
        self.last=n
        self.skipped+=gap
        self.previous_clock=stamp
        self.previous_frame=frame
        return Frame(n,gap,stamp,pub,now,meta,bgr,(self.edge-self.height)//2 if self.window else 0)
    def read(self,timeout=1.,*,first_eye_only=False,top_pair_only=False):
        """Copy the atlas, first eye or top two tiles. Windowed frames start at row_offset."""
        if top_pair_only and (first_eye_only or self.single_eye):
            raise ValueError('a pair requires an atlas and both eyes')
        if not 0<=timeout<=120:raise ValueError('timeout must be in [0,120]')
        deadline=time.monotonic()+timeout
        while True:
            f=self._sample(first_eye_only,top_pair_only)
            if f is not None:return f
            if time.monotonic()>=deadline:raise TimeoutError('no new frame')
            time.sleep(.001)
