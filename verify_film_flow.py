"""Reproduce irregular capture times and compare exact player bytes to the prior compositor."""
from types import SimpleNamespace as Obj
from rooftop_trials import Film
from night_report import ROOT,read
import cv2,queue,numpy as np,hashlib

class Digest:
    def __init__(self):self.payload=[]
    def write(self,b):self.payload.append(hashlib.sha256(b).digest())

def check(times,serials,shape,native=False):
    h,w=shape
    src=np.random.default_rng(172).integers(0,256,(2*h,3*w,3),dtype=np.uint8)
    dh,dw=(h,w) if native else (43,52)
    pad=4
    cells=[(j*3+i,pad+(dw+pad)*i,pad+(dh+pad)*j,dw,dh) for j in range(2) for i in range(3)]
    back=np.full((2*dh+28,3*dw+4*pad,3),253,np.uint8)
    def generate():
        for i,(t,serial) in enumerate(zip(times,serials,strict=True)):
            a=np.add(src,i%256,dtype=np.uint8)
            yield t,serial,[a[y*h:(y+1)*h,x*w:(x+1)*w] for y in range(2) for x in range(3)]
    ref=Digest();last=None;sequence=[]
    for t,serial,images in generate():
        while last and times[0]+len(sequence)/30<t:
            ref.write(last[1]);sequence.append(last[0])
        card=back.copy()
        for (_,l,r,x,y),im in zip(cells,images):
            card[r:r+y,l:l+x]=im if native else cv2.resize(im,(x,y),interpolation=cv2.INTER_AREA)
        last=(serial,card)
    for fast in [False,True]:
        f=Film.__new__(Film)
        f.parallel=fast;f.frames=queue.Queue();f.origin=None;f.n=f.holds=0
        f.fps=30;f.p=Obj(stdin=Digest());f.compose_ms=[];f.error=None
        f.used=[];f.write_ms=[];f.last=None;f.cells=cells;f.back=back;f.native=native;f.rgb_copy=False
        for entry in generate():f.frames.put(entry)
        f.frames.put(None);f.worker()
        if f.error:raise f.error
        assert f.p.stdin.payload==ref.payload and f.used==sequence
        assert f.n==len(sequence) and f.holds==len(sequence)-len(set(sequence))
        assert len(f.compose_ms)==(len(set(sequence)) if fast else len(times))
        assert np.all(back==253)
    print(h,w,'native' if native else 'area',len(times),len(sequence),len(set(sequence)),'exact')

if __name__=='__main__':
    cv2.setNumThreads(3)
    for k in (0,1):
        folder=ROOT/f'J_rigfilm1024_{k}/00_B739_ring'
        t=np.loadtxt(folder/'timestamps.csv',skiprows=1,delimiter=',')
        check(t[:,0],t[:,4].astype(int),(53,53))
    for h,w in [(39,70),(64,64),(80,124)]:
        times=[0.,.001,.024,1/30,.040,.187,.193,.208,.209,.288,.299,.300,.301]
        for native in (False,True):check(times,range(len(times)),(h,w),native)
