"""Develop radiance samples and encode a visual review of the scene.

Only consume complete frames in the current transient shot directory. Retain
the frame plan, full-size key frames, plate, per-frame statistics and film.
"""
import cv2,numpy as np,time,re,hashlib,zlib,sys,subprocess
from pathlib import Path
from sitegeo import ROOT,read_json,save_json
from fisheye_gallery import Plate,ink,teal,pale,Image
out=ROOT/'Results/FlightReview'
titles=dict(Gates='KDAB   /   Terminal apron',Ramp='Flight training ramp',Departure='C172P   /   Liftoff',
    Retraction='DA42   /   Gear retraction',Bank='DA62   /   Crosswind turn',Rotation='A320neo   /   Rotation',
    Campus='MicaPlex   /   Research park',Mast='B737-900   /   Fixed 28° view from the simulated mast',
    Roof='B737-900   /   From the MicaPlex mast, tracking lens',Touchdown='B737-900   /   Touchdown')

def curve(ev):
    radiance=(np.arange(65536)/65535.)**2*131072
    x=radiance*2**(-ev)
    y=np.clip(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14),0,1)
    return np.rint(255*np.where(y<=.0031308,12.92*y,1.055*y**(1/2.4)-.055)).astype('B')
def develop(paths,lut,film):
    total=None
    shape=(1440,2560) if film else (864,1536)
    for file in paths:
        img=cv2.imdecode(np.fromfile(file,'B'),cv2.IMREAD_UNCHANGED)
        assert img is not None and img.dtype==np.float32 and img.shape==(*shape,3)
        if total is None:total=img
        else:cv2.add(total,img,dst=total)
    return finish(total,len(paths),lut,film)
def finish(total,count,lut,film):
    if film:total=cv2.resize(total,(1920,1080),interpolation=cv2.INTER_AREA)
    if total.shape[2]==4:total=cv2.cvtColor(total,cv2.COLOR_RGBA2BGR)
    assert cv2.checkRange(total)[0]
    total*=65535**2/(131072*count)
    np.clip(total,0.,65535**2,out=total)
    np.sqrt(total,out=total)
    return lut[total.astype('uint16')]

def wait_for(file,timeout=85):
    start=time.monotonic()
    while not file.exists():
        if time.monotonic()-start>timeout:raise TimeoutError(file)
        time.sleep(.08)

def subtitles(plan):
    def clock(sec):
        q=round(sec*1000)
        return f'00:{q//60000:02d}:{q//1000%60:02d},{q%1000:03d}'
    rows=[]
    for i,k in enumerate(titles):
        where=[n for n,item in enumerate(plan['frames']) if item['shot']==k]
        start=where[0]/plan['fps']
        end=(where[-1]+1)/plan['fps']
        rows.append(f'{i+1}\n{clock(start)} --> {clock(end-.042)}\n{titles[k]}\n')
    path=out/'Chapters.srt'
    path.write_text('\n'.join(rows),encoding='utf8')
    return path

def encode(stream=None):
    cv2.setNumThreads(3)
    current=read_json(out/'Current.json')
    token=current['token'];key=current['key']
    assert re.fullmatch('[0-9a-f]{12}',token) and key in ('Proof','Film')
    plan=read_json(out/f'{key}.json')
    assert plan['token']==token
    film=plan['full']
    path=ROOT/'Sim/Saved/ReviewTemp'/token
    assert plan['fps']==24
    lut=curve(plan['exposure'])
    folder=out/key
    folder.mkdir(exist_ok=True)
    assert plan.get('stream',False)==bool(stream)
    if stream is None:wait_for(path/'0000.ready',180)
    count=0;summary=[]
    video=None
    preview=Plate(1632,1516 if not film else 150+479*((len(titles)+1)//2))
    preview.head('Airport and aircraft   /   Flight review','Three frames per shot. Unreal Engine with the detailed local Cesium site.' if not film else 'Ten inspection views. The two mast views use the same location as the six fisheyes, with different optics.')
    if film:
        dest=out/('Work_'+token+'.mp4')
        sub=subtitles(plan)
        cmd=['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pixel_format','bgr24','-video_size','1920x1080',
             '-framerate','24','-i','pipe:0','-i',str(sub),'-map','0:v','-map','1:s','-c:s','mov_text',
             '-disposition:s:0','0','-metadata:s:s:0','language=eng','-c:v','libx264','-threads','5','-preset','fast',
             '-crf','15','-vf','scale=out_color_matrix=bt709:out_range=tv','-pix_fmt','yuv420p',
             '-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-movflags','+faststart',str(dest)]
        video=subprocess.Popen(cmd,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    last=None
    try:
        for idx,record in enumerate(plan['frames']):
            flag=path/f'{idx:04d}.ready'
            steps=len(record['samples'])
            if stream is None:
                wait_for(flag)
                inputs=[path/f'{idx:04d}_{n}.hdr' for n in range(steps)]
                pixels=develop(inputs,lut,film)
            else:
                total=stream.read()
                for _ in range(steps-1):cv2.add(total,stream.read(),dst=total)
                pixels=finish(total,steps,lut,film)
                del total
            row=record['shot']
            n=list(titles).index(row)
            mini=cv2.resize(pixels,(320,180),interpolation=cv2.INTER_AREA)
            values=cv2.cvtColor(mini,cv2.COLOR_BGR2GRAY)
            assert float(values.std())>4 and 4<float(values.mean())<248,idx
            change=float(cv2.absdiff(last,mini).mean()) if last is not None else None
            last=mini
            summary.append(dict(frame=idx,shot=row,mean=float(values.mean()),std=float(values.std()),
                mean_change=change,crc=zlib.crc32(pixels)))
            if video:video.stdin.write(pixels.tobytes())
            middle=sum(q['shot']==row for q in plan['frames'])//2
            if not film or record['index']==middle:
                suffix=str(idx%3) if not film else ''
                cv2.imencode('.png',pixels,[cv2.IMWRITE_PNG_COMPRESSION,2])[1].tofile(folder/(row+suffix+'.png'))
                im=Image.fromarray(pixels[:,:,::-1])
                if film:
                    x,y=28+n%2*798,124+n//2*479
                    preview.photo(im,x,y,778,438)
                    preview.word(x,y+446,titles[row],18,teal,True)
            if not film:
                # The label shares the row with three equal-aspect proof images.
                x,y=246+452*(idx%3),125+n*281
                if idx==0:
                    preview=Plate(1632,140+281*len(titles))
                    preview.head('Flight review   /   Shot inspection','First, middle and final frame of each virtual camera move. Separate from the fixed fisheye sensors.')
                if idx%3==0:
                    for j,text in enumerate(titles[row].split('   /   ')):
                        preview.word(27,y+66+j*33,text.split(',')[0].split(' from the')[0],17,teal if not j else pale,not j)
                preview.photo(im,x,y,440,248)
            count+=steps
            # Remove only the intermediate samples just created by this unique shot.
            for p in (inputs+[flag] if stream is None else []):
                assert p.parent==path
                p.unlink()
            if idx%24==0:print(idx,row,round(float(values.mean()),2),flush=True)
    finally:
        if video:
            video.stdin.close()
            if video.wait(timeout=120)!=0:raise ValueError('encoder failure')
    wait_for(path/'complete')
    assert int((path/'complete').read_text())==count
    if film:
        dest.replace(out/'KDAB.mp4')
    save_json(out/(key+'Stats.json'),dict(samples=count,frames=summary,token=token))
    preview.im.save(out/(key+'Sheet.png'))
    print('Frames',len(summary),'Samples',count,'Unique',len(set(s['crc'] for s in summary)))
if __name__=='__main__':encode()
