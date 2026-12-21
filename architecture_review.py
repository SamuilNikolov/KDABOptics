"""Check installed park roof fixtures, optical surfaces and matching views."""
from sitegeo import ROOT,np,read_json,save_json
from audit_tiles import inspect,out
from PIL import Image,ImageDraw,ImageFont

folder=ROOT/'Results/Architecture'
cap=ROOT/'Results/Capture'
def audit():
    measured=read_json(folder/'measured_roofs.json')
    installed=read_json('Results/buildings.json')
    pts,faces,uv,atlas,_=inspect(out/'park.glb')
    assert atlas.shape==(4096,2048,3)
    changed=[]
    for original,new in zip(measured,installed,strict=True):
        for a,b in zip(original.get('sections',[]),new.get('sections',[]),strict=True):
            for key in ('footprint','axes','plane','points','ground','median_m','doors'):
                if not np.allclose(a[key],b[key],atol=.000001,rtol=0):changed.append([new['id'],key])
    assert not changed
    units=read_json(folder/'units.json')
    maxerr=0.
    for q in units:
        r=installed[q['parcel']]
        s=r['sections'][q['section']]
        p=pts[q['first']:q['last']]
        xy=(p[:,:2]-r['center'])@np.array(s['axes']).T
        mid=(xy.max(0)+xy.min(0))/2
        maxerr=max(maxerr,float(np.linalg.norm(mid-q['center'])))
        delta=p[:,2].max()-q['top']
        assert abs(delta-(.014 if q['median_m']>.65 else 0))<.0001
        assert q['points']>=18 and q['spread_m']<.251 and p[:,2].min()<q['top']-q['median_m']
    assert len(units)==12 and maxerr<.0002
    assert read_json('Results/park_qa.json')['loaded']
    return dict(candidates=len(units),samples=sum(k['points'] for k in units),max_center_error_m=maxerr,roof_changes=changed,
        totals=read_json('Results/tile_check.json')['totals'])

def title(d,x,y,s,size,b=False,accent=False):
    font='segoeuib' if b else 'segoeui'
    d.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',size),fill='#8be1cf' if accent else 'white' if b else '#b8cfe0')

def board():
    data=audit()
    im=Image.new('RGB',(1504,1650),'#111f2b')
    d=ImageDraw.Draw(im)
    title(d,25,13,'Research park    /    Foreground detail',30,True)
    title(d,25,60,'Initial reconstruction',20,True,True)
    title(d,770,60,'Revised surfaces and fittings',20,True,True)
    changes={}
    for i,(name,label,box) in enumerate([
          ('Lab','Research park    /    Lab and service bays',(110,480,1426,1110)),
          ('Storage','Storage complex    /    Doorways and rooftop fixtures',(0,425,1536,1160)),
          ('Entry','MicaPlex    /    North entrance',(0,490,1536,1225)),
          ('Runway','Rooftop    /    Approach toward 07R',(0,459,1536,1194))]):
        y=99+i*386
        title(d,25,y+339,label,18)
        a,b=[Image.open(path).convert('RGB') for path in [folder/(name+'_original.png'),cap/(name+'.png')]]
        for j,arr in enumerate((a,b)):
            im.paste(arr.crop(box).resize((716,334),Image.Resampling.LANCZOS),(25+j*740,y))
        err=abs(np.asarray(a,dtype=int)-np.asarray(b,dtype=int)).max(2)
        changes[name]=dict(over_5=int((err>5).sum()),sky_mae=float(err[:200].mean()))
    im.save(folder/'Comparison.png')
    im=Image.new('RGB',(1492,1134),'#101d2a')
    d=ImageDraw.Draw(im)
    title(d,22,14,'MicaPlex    /    Local 3D Tiles',28,True)
    for i,(name,label) in enumerate([('Dock','East bays'),('Locker','Storage'),('Lobby','MicaPlex'),('Gable','Hangar')]):
        x,y=21+735*(i%2),75+530*(i//2)
        view=Image.open(cap/(name+'.png')).convert('RGB').crop((0,268,1536,1280))
        im.paste(view.resize((713,470),Image.Resampling.LANCZOS),(x,y))
        title(d,x,y+477,label,20,True,True)
    im.save(folder/'Detail.png')
    data.update(comparison=changes)
    print(data)
    save_json(folder/'audit.json',data)
if __name__=='__main__':board()
