"""Check exact tile resampling on a test signal. Never read back the live stream."""
import cv2,numpy as np,time,concurrent.futures as futures
from night_report import export
def compare(e):
    # One atlas. Include discontinuities at every boundary.
    src=np.random.default_rng(17).integers(0,256,(2*e,3*e,3),dtype=np.uint8)
    cells=[src[j*e:(j+1)*e,i*e:(i+1)*e] for j in range(2) for i in range(3)]
    w=624
    def resize(img):return cv2.resize(img,(w,w),interpolation=cv2.INTER_AREA)
    def tiles():return [resize(c.copy()) for c in cells]
    def array():
        a=cv2.resize(src,(3*w,2*w),interpolation=cv2.INTER_AREA)
        return [a[j*w:(j+1)*w,i*w:(i+1)*w] for j in range(2) for i in range(3)]
    def threaded():return list(pool.map(resize,cells))
    out=[]
    ref=tiles()
    with futures.ThreadPoolExecutor(3) as pool:
        for fn in [tiles,array,threaded]:
            samples=[]
            for i in range(4):
                t=time.perf_counter()
                result=fn()
                if i:samples.append((time.perf_counter()-t)*1000)
            diffs=[cv2.absdiff(x,y) for x,y in zip(ref,result)]
            out.append(dict(edge=e,method=fn.__name__,median_ms=round(float(np.median(samples)),3),
                max_delta=int(max(d.max() for d in diffs)),changed_channels=sum(np.count_nonzero(d) for d in diffs)))
    return out
if __name__=='__main__':
    cv2.setNumThreads(3)
    a=[]
    for e in (1024,768,896,1280):
        rows=compare(e)
        for row in rows:print(*row.values())
        a.extend(rows)
    export('resize_cost.csv',a)
