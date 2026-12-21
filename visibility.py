"""Measure rendered target support with a synchronized no-aircraft pass. This is an oracle, never a detector."""
from sitegeo import *
from PIL import Image,ImageDraw
from optics import Lens
def visibility():
    cap=ROOT/'Sim/Saved/Optics'
    ref=Image.open(cap/'Reference.png').convert('RGB')
    clean=Image.open(cap/'Clean.png').convert('RGB')
    edge=ref.height//2
    rig=read_json('Data/rig.json')
    scene=read_json('Data/scene.json')
    result={}
    sheet=Image.new('RGB',(5*216,6*128),(14,22,31))
    draw=ImageDraw.Draw(sheet)
    for i,k in enumerate(rig['cameras']):
        lens=Lens(rig,k)
        row=result[k['id']]={}
        for j,ac in enumerate(scene['aircraft']):
            xyz=enu(*ac['llh'])
            uv,ok=lens.project(xyz)
            if not ok:continue
            radius=np.linalg.norm(ac['dimensions'])*.8
            r=int(np.ceil((lens.f*edge/lens.w)*1.75*np.arctan2(radius,np.linalg.norm(xyz-lens.eye))))+3
            p=(uv+.5)*edge/lens.w-.5
            x,y=np.round(p).astype(int)
            X,Y=i%3*edge,i//3*edge
            x0,y0=max(x-r,0),max(y-r,0)
            rect=X+x0,Y+y0,X+min(edge,x+r+1),Y+min(edge,y+r+1)
            a,b=[im.crop(rect) for im in (ref,clean)]
            d=abs(np.asarray(a).astype('i2')-np.asarray(b)).max(axis=2)
            v,u=np.nonzero(d>=10)
            label=ac['id']
            record=dict(anchor=p.tolist(),changed_px=len(u),peak=int(d.max()),roi_radius=r)
            if len(u):
                record.update(bbox=[int(x0+u.min()),int(y0+v.min()),int(x0+u.max()+1),int(y0+v.max()+1)])
            row[label]=record
            crop=x+X-26,y+Y-26,x+X+26,y+Y+26
            sample=ref.crop(crop)
            diff=abs(np.asarray(sample).astype('i2')-np.asarray(clean.crop(crop))).max(axis=2)
            delta=Image.fromarray(np.uint8(np.clip(diff*4,0,255)))
            l,t=j*216,i*128
            for k2,im in enumerate([sample,delta]):
                sheet.paste(im.resize((104,104),Image.Resampling.NEAREST),(l+2+k2*106,t+2))
            draw.text((l+4,t+109),f'cam{i}   {label}   {len(u)} px',fill='#c0dbe9')
    save_json('Results/visibility_'+str(edge)+'.json',result)
    sheet.save(ROOT/'Results/Visibility.png')
    print('Oracle difference counts', {k:{a:b['changed_px'] for a,b in v.items()} for k,v in result.items()})
    assert result['cam0']['A320neo']['changed_px']>=5
    return result
if __name__=='__main__':visibility()
