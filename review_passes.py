"""MicaPlex pixel inspection at the closest simulated passage of each model."""
from PIL import Image,ImageDraw,ImageFont
from sitegeo import ROOT,read_json,save_json,np
from sequence import locations,frames
from study_images import segments
import zlib
from pathlib import Path

def make(study):
    config,folder,out=locations(study)
    data=read_json(config)
    sheets=read_json(out/'support.json')
    spans=list(segments(study))
    records=list(frames(study))
    zoom=4
    width,height=100,62
    margin=32
    stride=width*zoom+12
    step=height*zoom+52
    board=Image.new('RGB',(margin*2+3*stride-12,120+len(spans)*step+46),'#0c1520')
    pen=ImageDraw.Draw(board)
    def font(size,bold=False):
        file=Path('C:/Windows/Fonts')/('segoeuib.ttf' if bold else 'segoeui.ttf')
        return ImageFont.truetype(str(file),size) if file.exists() else ImageFont.load_default(size=size)
    def text(x,y,label,size=17,col='#f9fbff',bold=False):
        pen.text((x,y),label,font=font(size,bold),fill=col)
    text(margin,20,'KDAB    /    MicaPlex aircraft passages',32,bold=True)
    text(margin,69,f"Unreal sensor pixels     •     {data['edge']} × {data['edge']} per lens     •     {data['grid']} × {data['grid']} integration     •     4× nearest-neighbour enlargement",19,'#a5bfd6')
    summary=[]
    for row,(key,span) in enumerate(spans):
        i=span[len(span)//2]
        meta,path=records[i]
        sheet=sheets[i]
        assert sheet['png_crc32']==zlib.crc32(path.read_bytes())
        items=[v for v in sheet['targets'] if v['id']==key and not v['partial'] and not v['ambiguous']]
        assert len(items)>=3
        selected=sorted(sorted(items,key=lambda v:-v['changed_px'])[:3],key=lambda v:v['camera'])
        actor=meta['aircraft'][key]
        results=dict(key=key,gear=actor['gear'],frame=i,time_s=meta['time_s'],views=[])
        y=112+row*step
        with Image.open(path) as image:
            for col,target in enumerate(selected):
                cam=target['camera']
                x=margin+col*stride
                u,v=np.rint(target['center']).astype(int)
                edge=meta['edge']
                a,b=cam%3*edge+u-width//2,cam//3*edge+v-height//2
                assert width/2<=u<edge-width/2 and height/2<=v<edge-height/2
                crop=image.crop((a,b,a+width,b+height)).convert('RGB')
                board.paste(crop.resize((width*zoom,height*zoom),Image.Resampling.NEAREST),(x,y+33))
                text(x,y,key,19,'#ffcc7a',True)
                text(x+112,y+2,f"cam{cam}     {target['range_m']:.0f} m",17,'#c1d6ec')
                text(x+294,y+2,f"{target['size']:.1f} px",17)
                results['views'].append(dict(camera=cam,box=target['box'],support=target['changed_px']))
                assert target['changed_px']>10
        summary.append(results)
    text(margin,board.height-44,'Three strongest complete views at closest approach. Pixel size is the longest projected box side. Selection uses simulation truth.',16,'#a5bfd6')
    board.save(out/'Passes.png')
    save_json(out/'pass_checks.json',summary)
    return summary
if __name__=='__main__':make('articulated')
