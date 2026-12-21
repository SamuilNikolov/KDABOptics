"""Compare cold and primed encoding on a synthetic step signal. No UE session."""
from rooftop_trials import Film,BASE,cv2,np,subprocess,save_json,read_json
from types import SimpleNamespace as Record
import tempfile,json,hashlib
from pathlib import Path
cv2.setNumThreads(1)
def verify(n):
    edge=384
    h=216 if n!=6 else edge
    frame=Record(meta=dict(edge=edge,cameras={f'cam{i}':dict(height=h,projection=int(n!=6),fov=100,fit=1) for i in range(n)}),
                 bgr=np.empty((edge*2,edge*3,3),'u1'))
    result=[]
    expected=np.array([48,48,101,145,145,217,217],int)
    for prime in [False,True]:
        with tempfile.TemporaryDirectory(dir=BASE) as temp:
            p=Path(temp)
            a=Record(prime=prime,program='timing',tag='synthetic',edge=edge)
            f=Film(a,p,frame,list(range(n)),'B739')
            try:
                for i,(t,luma) in enumerate(zip([0.,.058,.079,.152,.218],[48,101,145,217,66])):
                    frame.bgr.fill(luma)
                    frame.serial=i;frame.captured=t
                    f(frame)
            finally:f.close()
            info=read_json(p/'film.json')
            stats=read_json(p/'encoder.json')
            assert info['serials']==[0,0,1,2,2,3,3]
            assert info['held_slots']==3
            assert info['frames']==len(expected)
            assert stats['primed']==prime
            probe=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','frame=pts_time','-of','json',str(p/'Live.mp4')],check=True,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
            times=[float(row['pts_time']) for row in json.loads(probe.stdout)['frames']]
            assert len(times)==len(expected), (n,prime,times,info['serials'])
            assert np.allclose(times,np.arange(len(expected))/30,rtol=0,atol=1.e-6)
            stream=cv2.VideoCapture(str(p/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
            assert stream.isOpened()
            values=[]
            digest=hashlib.sha256()
            while True:
                ok,img=stream.read()
                if not ok:break
                digest.update(img)
                for _,x,y,w,h2 in f.cells:
                    values.append(round(float(img[y+h2//2-4:y+h2//2+4,x+w//2-4:x+w//2+4].mean())))
            stream.release()
            err=int(abs(np.asarray(values).reshape(-1,n)-expected[:,None]).max())
            assert err<=6,(err,values)
            result.append(dict(eyes=n,prime=prime,stats=stats,frames=len(times),max_level_error=err,digest=digest.hexdigest()))
    assert result[0]['digest']==result[1]['digest']
    print(n,'eyes, identical decoded frames and PTS', [round(r['stats']['first_write_ms'],2) for r in result])
    return result
if __name__=='__main__':
    save_json(BASE/'EncoderCheck.json',[v for count in (1,2,6) for v in verify(count)])
