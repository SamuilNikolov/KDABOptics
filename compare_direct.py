"""Compare a fixed optical scene with and without cached foreground compositing."""
from profile_approach import out,csvpath
from sitegeo import read_json,save_json,np
from optics import lens_from_record
from airframe_pose import posed_hull,animation
from flight import Fleet
from score_motion import project_hull
from study_images import image,lens_image
from PIL import Image,ImageFont,ImageDraw
import csv,sys,cv2

def units(mode):
    data=read_json(out/mode/'profile.json')
    result={}
    raw=list(csv.reader((csvpath/next(iter(data['unit']))).read_text(errors='replace').splitlines()))
    for phase in data['stages']:
        # Startup timing rows may be offset by a frame. Use the middle of each plateau.
        k=phase['stage']
        lo,hi=phase['raw'][5][1],phase['raw'][-6][1]
        stats={t:phase[t] for t in ('hz','frame_ms','latency_ms','skips')}
        # Ignore pauses caused by the harness writing diagnostic PNGs.
        # Display median frame rate, retain mean and reader skips separately.
        stats['median_hz']=1000/stats['frame_ms'][0]
        source=raw[lo+1:min(hi+2,169)]
        stats['unit_frames']=len(source)
        if len(source)>8:
            for field in ['GameThreadTime','RenderThreadTime','GPUTime','RHIThreadTime','GPUMem/LocalUsedMB']:
                idx=raw[0].index(field)
                stats[field]=float(np.median([float(row[idx]) for row in source]))
        result[k]=stats
        print(mode,k,round(stats['hz'],2),np.round(stats['latency_ms']),len(source),round(stats.get('GPUTime',-1),1))
    return result

def compare(modes):
    fleet=Fleet()
    data={m:units(m) for m in modes}
    board=Image.new('RGB',(1460,220+260*len(modes)),'#101a25')
    p=ImageDraw.Draw(board)
    def word(x,y,text,size=21,bright=False):
        font='segoeuib' if bright else 'segoeui'
        p.text((x,y),text,font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',size),fill='white' if bright else '#bed0dd')
    word(32,18,'MicaPlex    /    Direct sensor rendering cost',36,True)
    word(34,78,'1024 px sensors, two 1536 px close views and 2 × 2 sampling. Median frame rates at 950.9 s. Cloud time varies across runs.')
    for x,head in zip([34,250,605,920,1195],['Camera mode','Clear  /  A320neo','Cloud  /  A320neo','Clear  /  DA42','Clear  /  C172P']):
        word(x,126,head,20,True)
    for i,mode in enumerate(modes):
        y=175+i*260
        word(34,y,{'full':'Full','layered':'Wide cache¹','cached':'Dual cache¹','snapshot':'Snapshot'}[mode],24,True)
        for j,stage in enumerate(('clear','cloud')):
            a=data[mode][stage]
            word(34,y+48+j*67,stage.capitalize()+f"    {a['median_hz']:.1f} Hz")
            word(34,y+77+j*67,f"{a['latency_ms'][0]:.0f} ms median",18)
            config=read_json(out/mode/(stage+'1.json'))
            ref=read_json(out/'full'/(stage+'1.json'))
            assert config['time_s']==ref['time_s'] and config['accepted']==ref['accepted']
            assert config['grid']==ref['grid']==2 and config['edge']==1024 and config['cube']==1536
            for camera,spec in ref['cameras'].items():
                assert all(config['cameras'][camera][k]==v for k,v in spec.items() if k!='cached_detail')
                if mode in ('cached','snapshot'):assert config['cameras'][camera]['cached_detail']==spec['direct']
            before,_=image(out/'full'/(stage+'1.png'))
            now,_=image(out/mode/(stage+'1.png'))
            later,_=image(out/mode/(stage+'40.png'))
            delta=cv2.absdiff(now,before)
            a['mae']=float(delta.mean())
            a['changes_over_10']=int((delta.max(2)>10).sum())
            a['temporal_mae']=float(cv2.absdiff(now,later).mean())
            a['views']={}
            for c in [0,5]:
                lens=lens_from_record(config,c)
                d=lens_image(delta,c)
                a['views'][str(c)]=dict(mae=float(d.mean()),p99=float(np.percentile(d,99)))
                for k in ['A320neo','C172P','DA42']:
                    t=config['time_s']
                    state=fleet.at(t)[k];spec=fleet.info[k]
                    pose=animation(k,spec,t+spec['offset'])
                    body=posed_hull(k,pose['gear'],pose['shaft_deg'])
                    proj=project_hull(lens,dict(enu=state[:3],heading_pitch_roll=state[3:]),body)
                    x,z=np.rint(proj['center']).astype(int)
                    u,v,r,s=np.rint(proj['box']).astype(int)
                    rect=d[max(v-1,0):s+2,max(0,u-1):r+2]
                    a['views'][str(c)][k]=dict(mean=float(rect.mean()),max=int(rect.max()),over10=int((rect.max(2)>10).sum()))
                    if c!=(5 if k=='A320neo' else 0) or (j and k!='A320neo'):continue
                    raw=Image.fromarray(lens_image(now,c)[...,::-1])
                    w,h=(42,24) if k=='A320neo' else (32,24)
                    im=raw.crop((x-w,z-h,x+w,z+h)).resize((8*w,8*h),Image.Resampling.NEAREST)
                    left={'A320neo':250+j*355,'C172P':1195,'DA42':920}[k]
                    board.paste(im,(left,y))
                    word(left,y+199,f"cam{c}    |    {rect.mean():.2f} level mean error",17)
            print(mode,stage,'MAE',round(a['mae'],4),'direct',a['views']['5']['A320neo'])
    word(34,board.height-40,'¹ Earlier builds. Error is relative to the full render inside a projected rectangle. Foreground buildings can hide the smaller planes.',18)
    save_json(out/'comparison.json',data)
    board.save(out/'Comparison.png')

if __name__=='__main__':
    compare(['full','layered'] if '--baseline' in sys.argv else ['full','layered','cached','snapshot'])
