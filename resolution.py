"""Compare full-render samples from the same camera and timestamp, independently of detector output."""
from study_images import *
from PIL import Image,ImageDraw,ImageFont

def compare():
    out=ROOT/'Results'
    bg='#111c28';fg='#eff6fa';dim='#b8cfdf'
    canvas=Image.new('RGB',(1240,1120),bg)
    d=ImageDraw.Draw(canvas)
    def font(n):
        try:return ImageFont.truetype('segoeui.ttf',n)
        except OSError:return ImageFont.load_default(size=n)
    d.text((32,12),'MicaPlex   /   Angular sampling at closest approach',fill=fg,font=font(26))
    d.text((252,65),'1024 px sensor   /   1536 px cube',fill=dim,font=font(17))
    d.text((746,65),'2048 px sensor   /   2048 px cube',fill=dim,font=font(17))
    meta={};results=[]
    for study in ('fine','light','jets'):
        config,folder,path=locations(study)
        support=read_json(path/'support.json')
        for clip in read_json(config)['clips']:
            name=clip['subject']
            best=min(support,key=lambda r:abs(r['t']-clip['center_s']))
            assert abs(best['t']-clip['center_s'])<1.e-6
            choices={q['camera']:q for q in best['targets'] if q['id']==name and not q['partial'] and not q['ambiguous']}
            meta[name,study=='fine']=(folder/f"{best['frame']:04d}.png",best,choices)
    for index,name in enumerate(['C172P','DA42','DA62','A320neo','B739']):
        # Select closest to the optical axis, independently of the RGB or difference values.
        p,row,available=meta[name,False]
        sensors=set(available)&set(meta[name,True][2])
        cam=min(sensors,key=lambda i:np.linalg.norm(np.array(available[i]['center'])-511.5))
        y=108+index*194
        entry=dict(aircraft=name,camera=cam,time_s=row['t'],range_m=available[cam]['range_m'])
        d.text((32,y+40),name,fill=fg,font=font(22))
        d.text((32,y+79),f"cam{cam}    {entry['range_m']:.1f} m",fill=dim,font=font(16))
        for fine in (False,True):
            path,r,items=meta[name,fine]
            atlas,crc=image(path)
            assert crc==r['png_crc32'] and r['t']==row['t']
            t=items[cam]
            tile=lens_image(atlas,cam)
            size=tile.shape[0]
            px,py=np.rint(t['center']).astype(int)
            side=1+int(fine)
            patch=tile[py-18*side:py+18*side,px-60*side:px+60*side]
            assert patch.shape[:2]==(36*side,120*side)
            im=Image.fromarray(patch[:,:,::-1]).resize((480,144),Image.Resampling.NEAREST)
            x=250+494*int(fine)
            canvas.paste(im,(x,y))
            d.text((x+3,y+150),f"{t['changed_px']} changed pixels    /    {t['size']:.1f} px projected extent",fill=dim,font=font(14))
            entry[str(size)]=dict(changed_px=t['changed_px'],extent_px=t['size'])
        results.append(entry)
    d.text((32,1083),'Matched fields of view. Counts use the no-aircraft reference and are visibility diagnostics only.',fill=dim,font=font(16))
    canvas.save(out/'Resolution.png')
    save_json(out/'Studies/resolution.json',results)
    print([(q['aircraft'],q['1024']['changed_px'],q['2048']['changed_px']) for q in results])
if __name__=='__main__':compare()
