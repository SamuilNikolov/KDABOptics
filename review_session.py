"""Launch the isolated Unreal review and a bounded in-memory color pipeline."""
from pathlib import Path
import os,subprocess,time,struct,mmap,ctypes,sys,shutil
import cv2,numpy as np
from session_guard import claim
from review_path import generate,ROOT,out
from review_encode import encode
from sitegeo import read_json

class Exchange:
    def __init__(self,plan):
        self.width,self.height=plan['width'],plan['height']
        self.bytes=self.width*self.height*8
        self.memory=mmap.mmap(-1,256+2*self.bytes,tagname='Local\\KDABReview1_'+plan['token'])
        assert self.memory[:8]==bytes(8)
        struct.pack_into('<8sII',self.memory,0,b'KDABRV01',self.width,self.height)
        self.next=0
        self.job=None
        if not sys.platform.startswith('win') or os.environ.get('PROCESSOR_ARCHITECTURE')!='AMD64':
            raise RuntimeError('local review requires Windows x64')

    def read(self):
        # The writer publishes only complete frames and cannot reuse this
        # page until the fp16 data have been copied to owned linear floats.
        start=time.monotonic()
        while True:
            value=struct.unpack_from('<I',self.memory,64)[0]
            if value>self.next:break
            if self.job and self.job.poll() is not None:raise RuntimeError('Unreal exited at subframe '+str(self.next))
            if time.monotonic()-start>(30 if self.next else 150):raise TimeoutError('stalled graphics readback')
            time.sleep(.002)
        assert value<=self.next+2
        source=np.ndarray((self.height,self.width,4),dtype=np.int16,buffer=self.memory,
                          offset=256+self.bytes*(self.next%2))
        result=cv2.convertFp16(source)
        assert result.dtype==np.float32 and result.shape==source.shape
        del source
        self.next+=1
        # The only reader releases the slot with a naturally aligned 32-bit
        # x64 store, after the synchronous OpenCV conversion has returned.
        ctypes.c_uint32.from_buffer(self.memory,128).value=self.next
        return result
    def close(self):self.memory.close()

def selftest():
    import secrets
    buf=Exchange(dict(width=64,height=32,token=secrets.token_hex(6)))
    try:
        for n in range(5):
            data=(np.arange(64*32*4).reshape((32,64,4))*.25+n).astype('f2')
            buf.memory[256+n%2*buf.bytes:256+(n%2+1)*buf.bytes]=data.tobytes()
            struct.pack_into('<I',buf.memory,64,n+1)
            np.testing.assert_array_equal(buf.read(),data)
            assert struct.unpack_from('<I',buf.memory,128)[0]==n+1
    finally:buf.close()
    print('Five synchronized RGBA half-float transfers passed')

def run(full):
    selftest()
    if full and not shutil.which('ffmpeg'):raise ValueError('missing ffmpeg')
    with claim():
        before=time.monotonic()
        plan=generate(full,True)
        stream=Exchange(plan)
        try:
            cmd=['powershell.exe','-NoProfile','-File',str(ROOT/'ue.ps1'),'review']
            stream.job=subprocess.Popen(cmd,creationflags=subprocess.CREATE_NO_WINDOW)
            try:encode(stream)
            finally:stream.job.wait(timeout=125)
            if stream.job.returncode:raise RuntimeError('review failed, inspect Results/review.log')
            assert stream.next==sum(len(f['samples']) for f in plan['frames'])
            print('Captured',stream.next,'in',round(time.monotonic()-before,2),'seconds')
            shutil.copyfile(ROOT/'Results/review.log',out/('Film.log' if full else 'Proof.log'))
        finally:stream.close()
if __name__=='__main__':
    if '--test' in sys.argv:selftest()
    else:run('--film' in sys.argv)
