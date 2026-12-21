"""Visually check the rendered material changes without touching the source files."""
from sitegeo import ROOT,read_json,save_json,np
from PIL import Image,ImageDraw,ImageFont
import hashlib
def verify():
    dest=ROOT/'Results/Finish'
    latest=read_json('Results/part_import.json')
    version=hashlib.sha256((ROOT/'Scripts/optical_finishes.py').read_bytes()+(ROOT/'SourceAssets/Academy/manifest.json').read_bytes()).hexdigest()[:16]
    assert latest['success'] and len(latest['finishes'])==37
    for path,s in latest['finishes'].items():
        assert s['revision']==version
        asset=ROOT/'Sim/Content'/(path.removeprefix('/Game/')+'.uasset')
        assert asset.stat().st_size>1024
    for name,m in latest['parts'].items():
        asset=ROOT/'Sim/Content/Moving'/(name+'.uasset')
        references=asset.read_bytes()
        for slot in m['assigned']:
            prefix='/Game/OpticalFinishes/'+name.split('_')[0]+'/'+slot
            if prefix not in latest['finishes']:prefix='/Game/OpticalFinishes/DA62/'+slot
            assert prefix in latest['finishes'] and prefix.encode() in references,(name,prefix)
    rec={}
    sheet=Image.new('RGB',(1190,1576),'#101b25')
    draw=ImageDraw.Draw(sheet)
    def label(x,y,text,n=18,bold=False,color='#c1d1de'):
        font='segoeuib' if bold else 'segoeui'
        draw.text((x,y),text,fill=color,font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',n))
    label(23,12,'Aircraft surface inspection',29,True,'white')
    label(23,56,'Original imported surfaces',18,True,'#84dacc')
    label(607,56,'Revised paint, metal, rubber and canopy',18,True,'#84dacc')
    for i,key in enumerate(['C172P','DA42','DA62','A320neo','B739']):
        a,b=[Image.open(q).convert('RGB') for q in [dest/(key+'_import.png'),ROOT/f'Results/Capture/{key}.png']]
        assert a.size==b.size==(1536,1536)
        y=93+i*295
        for j,frame in enumerate([a,b]):
            rect=(312,562,1224,974)
            sheet.paste(frame.crop(rect).resize((560,253),Image.Resampling.LANCZOS),(23+584*j,y))
        label(23,y+257,key,16)
        diff=abs(np.asarray(a).astype('i2')-np.asarray(b)).max(2)
        active=diff>=5
        rec[key]=dict(changed_pixels=int(active.sum()),peak_change=int(diff.max()),corner_mae=float(diff[:180].mean()))
    sheet.save(dest/'Comparison.png')
    save_json(dest/'verification.json',dict(revision=version,parts=len(latest['parts']),changes=rec))
    print(rec)
if __name__=='__main__':verify()
