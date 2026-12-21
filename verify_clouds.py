"""Exercise material, layer parameters, settling and restoration with a fixed 3D scene."""
import time,cv2,bridge,argparse
from types import SimpleNamespace
from range_run import launch_capture,save_crop
from sitegeo import ROOT,save_json,read_json,np
from study_images import lens_image,image
from verify_stream import pct
from PIL import Image,ImageDraw,ImageFont

out=ROOT/'Results/Clouds'
def observe(sub,model,folder,noise):
    frame=sub.read(45)
    bridge.hub.push('replay','fleet',dict(t=1,seconds=11.04,rate=0))
    stats=[]
    latencies=[]
    for idx,cover in enumerate([0,.22,.44,.68,.9,0]):
        request=dict(t=idx+1,coverage=cover,base_m=1400,thickness_m=1900,density=1.)
        bridge.hub.push('clouds','site',request)
        frames=[]
        start=time.monotonic()
        while len(frames)<8:
            frame=sub.read(15)
            if time.monotonic()-start>22:raise TimeoutError('clouds not acknowledged')
            m=frame.meta
            layer=m['weather'].get('clouds',{})
            if layer.get('t')!=idx+1 or not m['settled'] or m['seek_stamp']!=1:continue
            assert all(np.isclose(v,layer[k]) for k,v in request.items()) and abs(m['time_s']-11.04)<.001
            assert 'aircraft' not in m and 'poses' not in m
            frames.append(frame)
            latencies.append(1000*(time.perf_counter()-frame.captured))
        hz=7/(frames[-1].captured-frames[0].captured)
        between=cv2.absdiff(frames[0].bgr,frames[-1].bgr)
        row=dict(request=request,hz=hz,settle_s=frames[0].captured-start,
                 mean_temporal_change=float(between.mean()),pixels_above_8=int((between.max(2)>8).sum()),
                 frame=frames[-1].meta['frame'])
        stats.append(row)
        print(idx,row,flush=True)
        save_json(folder/f'{idx}.json',row)
        save_crop(folder/f'{idx}.png',frames[-1].bgr)
        del frames
    return dict(latency_ms=pct(latencies),stages=stats,stats=sub.stats())

def board(folder):
    canvas=Image.new('RGB',(1400,1090),'#0e1a26')
    p=ImageDraw.Draw(canvas)
    def label(x,y,s,n=22,bright=False):
        p.text((x,y),s,fill='white' if bright else '#c5d2de',font=ImageFont.truetype('C:/Windows/Fonts/'+('segoeuib' if bright else 'segoeui')+'.ttf',n))
    label(28,17,'KDAB    /    Volumetric cloud test',34,True)
    label(29,70,'Same MicaPlex view, paused aircraft and sun. The coverage setting controls a material, not measured sky fraction.')
    metrics=[]
    for i in range(6):
        row=read_json(folder/f'{i}.json')
        raw,_=image(folder/f'{i}.png')
        if i==0:ref=raw.copy()
        diff=cv2.absdiff(raw,ref)
        record=dict(cover=row['request']['coverage'],mean=float(diff.mean()),pixels_above_8=int((diff.max(2)>8).sum()))
        metrics.append(record)
        print(i,record)
        x=26+(i%3)*454
        y=116+(i//3)*477
        photo=Image.fromarray(lens_image(raw,1)[...,::-1]).resize((431,431),Image.Resampling.LANCZOS)
        canvas.paste(photo,(x,y))
        label(x,y+435,f"Coverage {record['cover']:.2f}     /     {row['hz']:.1f} Hz",20)
    canvas.save(folder/'Sky.png')
    save_json(folder/'comparison.json',metrics)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--board',action='store_true')
    parser.add_argument('--name',choices=('test','tuned','profile'),default='test')
    parser.add_argument('--cube',choices=(768,1024,1280),type=int,default=1024)
    args=parser.parse_args()
    folder=out/args.name
    folder.mkdir(exist_ok=True,parents=True)
    if not args.board:
        settings=SimpleNamespace(label='standard',edge=768,cube=args.cube,electrons=0)
        launch_capture(folder,settings,{},observe,65)
    board(folder)
