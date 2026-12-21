"""Audit materials and compare both rendered sides of each training aircraft."""
from sitegeo import ROOT,read_json,save_json,np
from PIL import Image,ImageDraw,ImageFont
import hashlib
def review():
    imports=read_json('Results/part_import.json')['finishes']
    dest=ROOT/'Results/Livery'
    cap=ROOT/'Results/Capture'
    summary={}
    board=Image.new('RGB',(1780,1250),'#0d1824')
    d=ImageDraw.Draw(board)
    def label(x,y,label,pt=18,bold=False,color='#b6d2e3'):
        font='segoeuib' if bold else 'segoeui'
        d.text((x,y),label,fill=color,font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',pt))
    label(26,17,'KDAB   /   Training fleet',29,True,'#ffffff')
    label(26,65,'PORT',16,True,'#85decb')
    label(900,65,'STARBOARD',16,True,'#85decb')
    label(1260,26,'Synthetic markings    /    Unreal Engine   •   38° lateral views',18)
    for i,(key,item) in enumerate(read_json('SourceAssets/Academy/manifest.json').items()):
        path=ROOT/'SourceAssets/Academy'/item['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256']
        m='/Game/OpticalFinishes/Trim/'+path.stem
        refs=[k for k,p in imports.items() if p.get('trim','').split('.')[0]==m]
        assert len(refs)==(2 if key=='C172P' else 1),key
        for k in refs:
            asset=ROOT/'Sim/Content'/(k.removeprefix('/Game/')+'.uasset')
            assert m.encode() in asset.read_bytes()
        pair={}
        for j,side in enumerate(('Port','Starboard')):
            pic=Image.open(cap/(key+side+'.png')).convert('RGB')
            assert pic.size==(1536,1536)
            crop=pic.crop((80,509,1456,1040))
            data=np.asarray(crop,dtype='int16')
            r,g,b=np.moveaxis(data,2,0)
            gold=(r>80)&(r>g*1.12)&(g>1.7*b)&(r>2*b)
            pair[side]=int(gold.sum())
            board.paste(crop.resize((853,329),Image.Resampling.LANCZOS),(26+j*874,99+i*381))
        label(26,433+i*381,key,19,True,'#fff')
        before,after=[np.asarray(Image.open(p),dtype='int16') for p in (dest/(key+'_before.png'),cap/(key+'.png'))]
        summary[key]=dict(materials=refs,changed_pixels=int((np.abs(before-after).max(2)>10).sum()),warm_pixels=pair)
    board.save(dest/'Broadsides.png')
    board=Image.new('RGB',(1550,1440),'#0d1824')
    d=ImageDraw.Draw(board)
    label(24,14,'KDAB   /   Forward detail',29,True,'white')
    label(766,28,'Glazing    /    Motor cowls    /    Propellers    /    Landing gear',20)
    for i,key in enumerate(('C172P','DA42','DA62','B739','A320neo')):
        pic=Image.open(cap/(key+'Nose.png')).convert('RGB')
        x=22+(i%2)*756 if i<4 else 400
        y=84+(i//2)*449
        top=490 if key=='B739' else 429 if key=='A320neo' else 369
        crop=pic.crop((56,top,1480,top+764))
        board.paste(crop.resize((733,393),Image.Resampling.LANCZOS),(x,y))
        label(x,y+401,key,18,True,'#bbdeda')
    board.save(dest/'Forward.png')
    save_json(dest/'review.json',summary)
    print(summary)
if __name__=='__main__':review()
