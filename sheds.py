"""Lidar-fit park roof planes and illustrative architectural finishes in one GLB.
Use rectangular sub-sections for discontinuous elevations and joined roofs.
Base in ENU metres. Local Y points right to match detail.Mesh conventions.
"""
from park_roofs import parcels,cam
from detail import Mesh
from sitegeo import ROOT,np,save_json
from ground import Ground
import cv2

def palette():
    # Horizontal strips underneath the roof stock. BGR, sRGB.
    tex=np.full((2048,2048,3),160,np.uint8)
    rng=np.random.default_rng(7262)
    patches={}
    for j,tone in enumerate([[182,178,172],[155,158,161],[198,196,193],[136,132,125]]):
        y=j*256
        fine=rng.normal(0,2.5,(256,2048))
        streaks=cv2.resize(rng.normal(0,4,(1,340)),(2048,256))
        rain=cv2.resize(rng.normal(0,4,(7,96)),(2048,256),interpolation=cv2.INTER_CUBIC)
        apron=-7*np.exp(-np.minimum(np.arange(256),255-np.arange(256))[:,None]/13)
        tex[y:y+256]=np.clip(tone+(fine+streaks+rain+apron)[:,:,None],0,255)
        patches['roof'+str(j)]=(4,y+4,2038,248)
    bands={'wall':[188,185,181],'door':[132,132,127],'light':[203,201,197],
           'blue':[111,75,54],'shut':[119,108,96],'steel':[162,158,151],
           'dark':[47,43,39],'base':[118,121,125],'trim':[145,136,126],
           'window':[84,65,43],'gutter':[117,118,118],'handle':[184,182,183],
           'bronze':[62,75,105],'roofedge':[91,90,86],'panel':[166,171,172],
           'navy':[93,70,50]}
    for i,(key,color) in enumerate(bands.items()):
        y=1024+(i//4)*256;x=(i%4)*512
        panel=tex[y:y+256,x:x+512]
        panel[:]=color
        if key in ('wall','panel','steel'):
            panel[:,::15]-=18
            panel[:,1::15]+=12
            panel[-34:]-=12
        if key in ('door','shut','blue','navy'):
            panel[::7]-=16
            panel[1::7]+=8
            panel[:9]-=19
            panel[:,:8]-=18
            panel[:,-8:]-=16
            panel[-11:]-=15
            panel[-42:-38,220:292]=[193,192,180]
        if key=='window':
            panel[6:14]+=19
            panel[:,::76]=[162,162,155]
            panel[:,1::76]=[133,134,129]
        panel[:]=np.clip(panel.astype('f')+rng.normal(0,1.8,panel.shape[:2])[:,:,None],0,255)
        patches[key]=(x+3,y+3,506,250)
    from hangar_surfaces import expand
    return expand(tex,patches),patches

def sections(i,dim):
    # Breaks correspond to distinct modes in local class 6 height profiles.
    x,y=dim/2
    if i==1:return [(-x,-23,-y,y,-38.05,'hangar'),(-23,x,-y,0.,-7.4,'hangar')]
    if i==3:return [(-x,52.1,-y,y,5.1,'storage'),(52.1,x,-y,y,None,'office')]
    if i==7:return [(-x,-2.35,-9.5,y,-9.8,'office'),(-2.35,x,-y,y,6.3,'office')]
    if i==11:return [(-10,x,-y,-6,None,'small'),(-x,x,-6,y,1.7,'office')]
    ridge={2:-5.5,4:-10.45,8:0,12:0,13:0,14:0,15:0,16:0}
    kind='storage' if i in (2,5,6,10) else 'lab' if i==4 else 'office' if i in (8,12,13) else 'small'
    return [(-x,x,-y,y,ridge.get(i),kind)]

def model(uv,z,a,b,t,u,ridge):
    x,y=uv.T
    selected=(x>a)&(x<b)&(y>t)&(y<u)
    x,y=x[selected],y[selected]
    obs=z[selected]
    def design(x,y):
        return np.column_stack([x,y,np.ones_like(x),np.abs(y-ridge) if ridge is not None else np.zeros_like(x)])
    mat=design(x,y)
    weight=np.ones(len(x))
    assert len(x)>100
    for _ in range(8):
        coeff=np.linalg.lstsq(mat*weight[:,None],obs*weight,rcond=None)[0]
        error=abs(mat@coeff-obs)
        weight=np.minimum(1,.09/np.maximum(error,.001))
    def surface(l,r):
        return l*coeff[0]+r*coeff[1]+coeff[2]+(abs(r-ridge)*coeff[3] if ridge is not None else 0)
    return surface,dict(points=int(len(x)),plane=coeff.tolist(),median_m=float(np.median(error)),
         p95_m=float(np.percentile(error,95)),within_15cm=int((error<.15).sum()))

def emit(mesh,P,i,foot,roof,ground,kind,stats):
    a,b,t,u,ridge=foot
    def box(x0,x1,y0,y1,z0,z1,material,side=None):
        if x1<=x0 or y1<=y0 or z1<=z0:raise ValueError((i,x0,x1,y0,y1,z0,z1))
        mesh.block(x0,x1,y0,y1,z0,z1,P[material],P[side or material])
    # One slope per side of the measured break. Apply metal edge caps only at
    # exterior eaves. Roof receives no baked cast shadows.
    cuts=[t,u] if ridge is None else [t,ridge,u]
    eaves=min(roof(x,y) for x in (a,b) for y in cuts)
    floor=min(ground+.12,eaves-1.9)
    wall='panel' if kind=='storage' else 'light' if kind=='office' else 'wall'
    if kind in ('hangar','lab','office','storage'):
        wall='rib'+str({'hangar':2,'lab':0,'office':1,'storage':3}[kind])
    stats.update(ground=ground,eave_min=float(eaves),floor=float(floor),doors=0)
    for j,(low,high) in enumerate(zip(cuts,cuts[1:])):
        v=[(x,y,roof(x,y)) for x,y in [(a,low),(a,high),(b,high),(b,low)]]
        row='roof'+str((i+j)%3)
        mesh.quad(*v,P[row])
        for k,p in enumerate(v):
            if k==1 and j<len(cuts)-2 or k==3 and j>0:continue
            q=v[(k+1)%4]
            # Repeat the wall stock at real-world panel spacings.
            count=max(1,int(np.linalg.norm(np.subtract(q,p))//6))
            for s,e in zip(np.linspace(q,p,count+1)[:-1],np.linspace(q,p,count+1)[1:]):
                mesh.quad(s,e,(*e[:2],floor-3),(*s[:2],floor-3),P[wall])
        # Raised rib with two facets, following the same fitted roof plane.
        step=.78 if kind in ('lab','hangar') else .92
        for x in np.arange(a+.18,b-.11,step):
            def point(dx,y,dz):return (x+dx,y,roof(x+dx,y)+dz)
            for dl,dr,hl,hr,shade in [(0,.034,.002,.038,'roofedge'),(.034,.063,.038,.002,'light')]:
                mesh.quad(point(dl,low,hl),point(dl,high,hl),point(dr,high,hr),point(dr,low,hr),P[shade])
        for x in (a,b):
            left=roof(x,low);right=roof(x,high)
            sign=-1 if x==a else 1
            x+=.05*sign
            quad=[(x,low,left+.055),(x,high,right+.055),(x,high,right-.21),(x,low,left-.21)]
            if sign<0:quad.reverse()
            mesh.quad(*quad,P['trim'])
    def sidepanel(s,x1,x2,z1,z2,offset,key):
        y=(t if s<0 else u)+s*offset
        verts=[(x1,y,z2),(x2,y,z2),(x2,y,z1),(x1,y,z1)]
        if s>0:verts=[verts[i] for i in (1,0,3,2)]
        rect=P[key]
        if key.startswith(('sign','number')):
            left,top,width,height=rect
            rect=(left+width,top,-width,height)
        mesh.quad(*verts,rect)
    def casing(side,y,x0,x1,d0,d1,z0,z1,material):
        lo,hi=sorted((y+side*d0,y+side*d1))
        box(x0,x1,lo,hi,z0,z1,material)
    for side,y in [(-1,t),(1,u)]:
        e=min(roof(a,y),roof(b,y))
        # Ribbon gutter, base and downspouts.
        z=roof((a+b)/2,y)
        box(a-.09,b+.09,y-.11,y+.11,z-.16,z+.036,'gutter')
        box(a-.02,b+.02,y-.044,y+.044,floor-.6,floor+.17,'base')
        span=b-a
        if kind=='storage':
            n=max(1,round(span/3.14))
            opening=min(e-.33,floor+2.44)
            for k in range(n):
                l=a+span*k/n+.24
                r=a+span*(k+1)/n-.24
                sidepanel(side,l-.095,r+.095,floor-.08,opening+.125,.023,'dark')
                variant=3 if i in (2,3,6) else 2
                if k>2 and (k+17*i)%11==0:variant=1
                sidepanel(side,l,r,floor,opening,.052,'bay'+str(variant))
                # Small numbered overhead plates and lock blocks on the hinge side.
                mid=(l+r)/2
                sidepanel(side,mid-.16,mid+.16,opening-.32,opening-.08,.062,'number'+str(k%16+1))
                casing(side,y,l+.057,l+.21,.056,.091,floor+.84,floor+.94,'handle')
                casing(side,y,l+.13,l+.177,.083,.115,floor+.805,floor+.913,'amber')
                if k%6==2:
                    casing(side,y,l-.106,l+.2,.09,.27,opening+.04,opening+.19,'gutter')
                    casing(side,y,l-.098,l+.19,.14,.263,opening+.022,opening+.045,'lamp')
                post=y+.055*side
                box(l-.19,l-.05,post-.076,post+.076,floor-.26,opening+.17,'trim')
                stats['doors']+=1
        elif kind in ('hangar','lab'):
            n=max(1,round(span/16))
            top=min(e-.75,floor+6.1)
            for k in range(n):
                l=a+span*k/n+.33
                r=a+span*(k+1)/n-.33
                if kind=='lab' and k%2:
                    sidepanel(side,l,r,top-1.22,top,.055,'pane')
                    sidepanel(side,l+.22,l+1.62,floor-.05,floor+2.325,.042,'lead')
                    sidepanel(side,l+2.,r-.5,floor+1.,floor+2.26,.071,'pane')
                    sidepanel(side,l+2.,r-.5,top+.38,top+1.66,.064,'pane')
                    casing(side,y,l-.07,r,.05,1.18,floor+2.45,floor+2.62,'lead')
                    casing(side,y,l+.21,l+1.77,.03,1.14,floor+2.62,floor+2.75,'trim')
                    for xx in (l+.08,(l+r)/2,r-.19):
                        casing(side,y,xx,xx+.075,.97,1.05,floor-.42,floor+2.48,'gutter')
                    sidepanel(side,l+2.4,r-.95,top-3.1,top-1.72,.09,'sign0')
                    sidepanel(side,l+.3,l+1.52,floor,floor+2.23,.052,'blue')
                    continue
                sidepanel(side,l-.1,r+.1,floor-.2,top+.2,.036,'dark')
                for x1,x2 in zip(np.linspace(l,r,5)[:-1],np.linspace(l,r,5)[1:]):
                    sidepanel(side,x1,x2-.07,floor,top,.06,'rib'+str((i+k)%2))
                    sidepanel(side,x1+.07,x2-.13,top-1.64,top-.89,.082,'pane')
                    casing(side,y,x1,x2-.07,.063,.128,top-1.7,top-1.64,'handle')
                    casing(side,y,x1,x1+.074,.061,.145,floor,top,'trim')
                    casing(side,y,x1,x2-.07,.064,.093,floor+.12,floor+.46,'lead')
                sidepanel(side,l+.3,l+1.26,top-2.66,top-1.95,.126,'number'+str(k+1))
                for xx in (l+.12,r-.12):
                    casing(side,y,xx-.075,xx+.075,.34,.49,floor-.52,floor+.97,'amber')
                    casing(side,y,xx-.082,xx+.082,.331,.50,floor+.64,floor+.74,'rubber')
                casing(side,y,l-.13,l+.28,.085,.64,top+.24,top+.38,'lead')
                casing(side,y,l-.097,l+.25,.352,.587,top+.219,top+.247,'lamp')
                post=y+.135*side
                box(l-.2,r+.2,post-.17,post+.17,top+.07,top+.24,'trim')
                stats['doors']+=1
        elif kind=='office':
            n=max(1,round(span/4.8))
            for k in range(n):
                l=a+span*k/n+.38
                r=a+span*(k+1)/n-.38
                if k==n//2:
                    sidepanel(side,l,r,floor,floor+2.2,.055,'window')
                    post=y+.52*side
                    box(l-.28,r+.28,post-.62,post+.62,floor+2.38,floor+2.54,'trim')
                else:sidepanel(side,l,r,floor+.91,floor+2.18,.045,'window')
                if e-floor>5.7:sidepanel(side,l,r,floor+3.54,floor+4.81,.064,'window')
        if kind in ('hangar','lab','office'):
            strip=1.22 if kind=='lab' else .56 if kind=='hangar' else .41
            for x1,x2 in zip(np.linspace(a,b,7)[:-1],np.linspace(a,b,7)[1:]):
                sidepanel(side,x1,x2,e-strip-.12,e-.11,.092,'fascia'+str((i+1)%4))
            casing(side,y,a,b,.051,.29,e-strip-.15,e-strip-.08,'gutter')
        if kind=='storage':
            casing(side,y,a,b,.083,.189,e-.28,e-.159,'trim')
        for x in np.linspace(a+.14,b-.14,2+int(span//20)):
            post=y+.103*side
            box(x-.058,x+.058,post-.062,post+.062,floor-.21,roof(x,y)-.08,'gutter')
    for x,sign in [(a,-1),(b,1)]:
        # Trim and recesses on the end walls visible from the optical station.
        w=x+sign*.034
        box(w-.07,w+.07,t-.065,u+.065,floor-.24,floor+.18,'base')
        for y in np.linspace(t+.13,u-.13,2+int((u-t)//4)):
            box(w-.066,w+.066,y-.07,y+.07,floor-.16,roof(x,y)-.1,'trim')
        if kind in ('office','lab','hangar'):
            for y in np.arange(t+.68,u-2.8,3.8):
                for z in np.arange(floor+1.14,eaves-1.17,3.8):
                    points=[(w,y,z+1),(w,y+2.7,z+1),(w,y+2.7,z),(w,y,z)]
                    if sign<0:points.reverse()
                    mesh.quad(*points,P['pane'])
                    c=w+sign*.048
                    box(c-.106,c+.106,y-.08,y+2.78,z-.088,z,'steel')
            if kind in ('lab','hangar'):
                c=w+sign*.10
                box(c-.083,c+.083,t-.11,u+.11,eaves-.76,eaves-.26,'blue')
                box(c-.103,c+.103,t-.11,u+.11,eaves-.82,eaves-.753,'amber')
                for y in np.arange(t+1.2,u-2.,12.):
                    q=w+sign*.36
                    box(q-.36,q+.36,y,y+.79,floor-.16,floor+1.13,'steel','vent')
                    box(q-.393,q+.393,y-.025,y+.814,floor+1.13,floor+1.19,'light')
                    box(c-.05,c+.05,y+.95,y+1.04,floor-.31,eaves-.79,'gutter')
        if kind=='storage':
            box(w-.05,w+.05,t+.16,u-.16,eaves-.56,eaves-.37,'blue')

def build(glb):
    tex,patches=palette()
    result=Mesh()
    report=[]
    heights=Ground()
    for i,c,center,dim,mat,uv,z,area in parcels():
        dist=cv2.pointPolygonTest(c,(600,600),True)/2
        record=dict(id=i,samples=len(uv),camera_inside_m=dist,roof_local_m=float(np.median(z)))
        report.append(record)
        if i==0:
            assert dist>0
            record.update(model='micaplex.glb',roof_local_m=float(cam[2]))
            continue
        if i==9:
            # Incomplete footprint at the local scan limit, already built on district.glb.
            record.update(model='district.glb')
            continue
        record.update(center=center.tolist(),axes=mat.tolist(),size=dim.tolist(),sections=[])
        for a,b,t,u,ridge,kind in sections(i,dim):
            # Three gables have a ridge transverse to the combined footprint.
            rot=i==7 or (i==1 and a<-40)
            mapping=np.array([[0,1],[-1,0]])@mat if rot else mat
            if rot:a,b,t,u,ridge=t,u,-b,-a,-ridge
            roof,info=model(uv@mat@mapping.T,z,a,b,t,u,ridge)
            info['axes']=mapping.tolist()
            info.update(footprint=[a,b,t,u],ridge=ridge,style=kind,first=len(result.verts))
            m=Mesh()
            p=np.array([(a,t),(a,u),(b,u),(b,t),((a+b)/2,(t+u)/2)])@mapping+center
            base=float(np.median(heights.z(p)))
            emit(m,patches,i,(a,b,t,u,ridge),roof,base,kind,info)
            pts=np.asarray(m.verts)
            pts[:,:2]=pts[:,:2]@mapping+center
            result.faces.extend(np.array(m.faces)+len(result.verts))
            result.verts.extend(pts)
            result.uv.extend(m.uv)
            info['last']=len(result.verts)
            record['sections'].append(info)
    from roof_units import add_units
    add_units(result,report,patches)
    save_json('Results/buildings.json',report)
    print('Park roof planes and elevations',len(report),len(result.faces),'triangles')
    return glb('park.glb',np.array(result.verts),result.faces,np.array(result.uv)/[2048,4096],tex)
if __name__=='__main__':
    from tiles import glb
    build(glb)
