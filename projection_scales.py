"""Local angular sampling for each radial projection at the same field and diameter."""
from optical_calibration import preset,profiles,coefficients
from optics import radial,np
from fisheye_gallery import Plate,pale,ink,teal,gold
from sitegeo import ROOT,save_json

def scales(profile,theta):
    k=coefficients(profile)
    f=512/radial(np.deg2rad(profile['fov']/2),k)
    px=f*radial(theta,k)
    dr=f*(1+sum((2*i+1)*theta**(2*i)*v for i,v in enumerate(k,1)))
    tangential=np.divide(px,np.sin(theta),out=np.full_like(theta,f),where=theta>0)
    return px,np.deg2rad(dr),np.deg2rad(tangential)

def run():
    data={}
    board=Plate(1600,827)
    board.head('A degree near the rim','Full field 160° at 1024 px. A small aircraft can span different numbers of pixels depending on orientation and distance from the axis.')
    seq=np.linspace(0,80,401)
    t=np.radians(seq)
    colors=(teal,'#88bfff',gold,'#ce92eb')
    for i,key in enumerate(profiles):
        x=107+371*i
        board.d.line((x,160,x+44,160),fill=colors[i],width=4)
        board.word(x+56,149,key.capitalize(),21,ink,True)
        r,a,b=scales(preset(key,160),t)
        assert np.max(abs(np.gradient(r,seq,edge_order=2)-a))<.001
        assert abs(r[-1]-512)<.001
        assert min(a)>0 and max(a)<12 and min(b)>0 and max(b)<12
        data[key]=dict(degrees=seq.tolist(),radius_px=r.tolist(),radial=a.tolist(),tangential=b.tolist())
    for h,label in enumerate(['Radial    /    pixels per degree','Tangential    /    pixels per degree']):
        x=90+h*785
        board.word(x,217,label,21,ink,True)
        for v in range(0,13,2):
            y=638-v*31
            board.d.line((x,y,x+617,y),'#324558',1)
            board.word(x-17,y,str(v),16,pale,False,'rm')
        for d in range(0,81,20):
            board.word(x+d*617/80,655,str(d)+'°',17,pale,False,'mt')
        for i,key in enumerate(profiles):
            val=data[key][('radial','tangential')[h]]
            board.d.line([(x+a*617/80,638-z*31) for a,z in zip(seq,val)],fill=colors[i],width=4)
            if h==0 or i==0:board.word(x+632,638-val[-1]*31,f'{val[-1]:.2f}',17,colors[i] if h==0 else ink,True,'lm')
    board.word(88,709,'Horizontal axes show the angle between the viewing ray and the optical axis. The tangential scale is shared at the rim because all models fill the circle.',18)
    board.word(88,750,'These are local derivatives of the implemented projections. They exclude image blur, underlying cube resolution, obstructions and sensor noise.',18)
    path=ROOT/'Results/Intrinsics'
    path.mkdir(exist_ok=True,parents=True)
    board.im.save(path/'Scales.png')
    save_json(path/'scales.json',data)
if __name__=='__main__':run()
