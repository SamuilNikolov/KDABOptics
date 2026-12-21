"""Decode both review exports and keep measured differences from the captured reference."""
from sitegeo import ROOT,read_json,save_json,np
from fisheye_gallery import Plate,ink,pale,gold,teal,Image
from review_encode import titles
import cv2,hashlib,subprocess,sys,json,os

def inspect(kind):
    film=kind=='FlightReview'
    root=ROOT/'Results'/kind
    path=root/('KDAB.mp4' if film else 'Control.mp4')
    desc=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))
    v=next(q for q in desc['streams'] if q['codec_type']=='video')
    assert v['codec_name']=='h264' and v['pix_fmt']=='yuv420p'
    shape=(1080,1920) if film else (914,1600)
    fps=24 if film else 12
    assert (v['height'],v['width'])==shape and v['r_frame_rate']==str(fps)+'/1'
    source=read_json(root/('FilmStats.json' if film else 'Control.json'))
    if film:
        assert any(s['codec_type']=='subtitle' for s in desc['streams'])
        plan=read_json(root/'Film.json')
        assert plan['token']==source['token'] and plan['full']
        n=len(plan['frames'])
        assert sum(len(row['samples']) for row in plan['frames'])==source['samples']
        assert len(set(q['crc'] for q in source['frames']))==n
        keys={q['frame']:q['shot'] for q in source['frames'] if q['frame']==sum(t['shot']==q['shot'] for t in source['frames'])//2+next(i for i,l in enumerate(source['frames']) if l['shot']==q['shot'])}
        assert list(keys.values())==list(titles)
    else:
        n=source['video_frames']
        assert n==source['presented']+source['duplicates']
        keys={next(x['index'] for x in source['frames'] if x['stamp']==j and x['phase']=='monitoring'):str(j) for j in range(4)}
    assert int(v['nb_frames'])==n and abs(float(v['duration'])-n/fps)<.003
    old=os.getcwd()
    os.chdir(root)
    try:
        video=cv2.VideoCapture(path.name)
        assert video.isOpened()
        stats=[];prev=None;errors={}
        panel=Plate(1488,142+len(keys)//2*445)
        panel.head('Flight review   /   Encoded frames' if film else 'Live rig   /   Encoded frames',
            f'{n:,} frames at {fps} fps   /   {shape[1]} × {shape[0]}   /   {n/fps:.2f} seconds')
        for i in range(n):
            ok,a=video.read()
            assert ok and a.shape[:2]==shape
            small=cv2.resize(a,(320,180),interpolation=cv2.INTER_AREA)
            delta=float(cv2.absdiff(small,prev).mean()) if prev is not None else None
            prev=small
            assert small.std()>4 and 4<small.mean()<247
            stats.append(dict(index=i,mean=float(small.mean()),change=delta))
            if i in keys:
                key=keys[i]
                ref=cv2.imdecode(np.fromfile(root/('Film/'+key+'.png' if film else 'Layout'+key+'.png'),np.uint8),cv2.IMREAD_COLOR)
                d=cv2.absdiff(a,ref)
                errors[key]=[float(d.mean()),float(np.percentile(d,95))]
                assert d.mean()<6 and np.percentile(d,95)<18,(key,errors[key])
                ix=list(keys).index(i)
                x,y=30+ix%2*723,130+ix//2*445
                h=round(shape[0]*701/shape[1])
                panel.photo(Image.fromarray(a[:,:,::-1]),x,y,701,h)
                title=titles[key] if film else f"Layout {key}     /     {source['layouts'][key]['cameras']['cam0']['fov']}°"
                panel.word(x,y+h+13,title,18,teal,True)
        assert not video.read()[0]
        video.release()
    finally:os.chdir(old)
    panel.im.save(root/'Decoded.png')
    report=dict(name=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),bytes=path.stat().st_size,
                rate=fps,resolution=[shape[1],shape[0]],seconds=n/fps,decoded=n,errors=errors,frames=stats)
    save_json(root/'MovieQA.json',report)
    print(path.name,n,n/fps,'s',report['bytes'],'bytes, sample RGB error mean/p95',errors)

if __name__=='__main__':
    cv2.setNumThreads(2)
    for name in sys.argv[1:] or ['FlightReview','Monitor']:
        if name not in ('FlightReview','Monitor'):raise ValueError('expected FlightReview or Monitor')
        inspect(name)
