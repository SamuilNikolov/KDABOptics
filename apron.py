"""Two close detail zones on existing field-sector triangles.
Ground albedo only, no decal depth offset. Meter coordinates, BGR paint.
"""
from sitegeo import np,ROOT,save_json,read_json
import cv2
from collections import defaultdict
from pathlib import Path

# Uniform 10 cm texel spacing. Select triangles by centroid with a guard
# margin larger than a base triangle so no vertex can overrun a patch.
patches={'pier':((-296,418),3840,3200),'south':((306,-117),3840,2240)}
def allocate(parts):
    detail=defaultdict(list)
    for key,sets in parts.items():
        tri=np.vstack(sets)
        centers=tri.mean(1)[:,:2]
        take=np.zeros(len(tri),bool)
        for name,(center,w,h) in patches.items():
            selected=(abs(centers-center)<(np.array([w,h])*.05-14)).all(1)
            assert not (take&selected).any()
            take|=selected
            if selected.any():detail[name].append(tri[selected])
        parts[key]=[tri[~take]]
    return detail

def paint(base,name,center):
    h,w=base.shape[:2]
    canvas=base.copy()
    rng=np.random.default_rng(39207)
    white=(206,211,215)
    yellow=(35,162,216)
    dark=(71,72,74)
    if name=='pier':
        origin=np.array([-290.,390.])
        theta=np.deg2rad(-10.2)
    else:
        origin=np.array(center)
        theta=0.
    axes=np.array([[np.cos(theta),np.sin(theta)],[-np.sin(theta),np.cos(theta)]])
    def at(points):return np.rint(((np.array(points)@axes+origin-center)*[10,-10]+[w/2-.5,h/2-.5])*16).astype('i')
    def line(points,color,width):
        cv2.polylines(canvas,[at(points)],False,color,max(1,round(width*10)),cv2.LINE_AA,4)
    def poly(points,color):
        cv2.fillPoly(canvas,[at(points)],color,cv2.LINE_AA,4)
    def box(a,b,c,d,color):poly([(a,b),(c,b),(c,d),(a,d)],color)
    def dash(a,b,color,width=.17,period=3):
        n=int(np.linalg.norm(np.subtract(a,b))/period)
        pts=np.linspace(a,b,n*2+1)
        for p,q in zip(pts[::2],pts[1::2]):line([p,q],color,width)
    if name=='pier':
        # Reference axes match the elevated pier and approximate on-ground apron outline.
        x0,x1=-117.,112.
        y0,y1=-73.,112.
        box(x0,y0,x1,y1,(147,148,152))
        for i in range(-19,19):
            for j in range(-12,19):
                a,b=i*6.,j*6.
                v=int(rng.normal(157,5))
                box(a,b,a+6,b+6,(v-5,v-2,v+1))
        for i in range(-19,20):line([(i*6,y0),(i*6,y1)],(111,114,115),.065)
        for j in range(-12,20):line([(x0,j*6),(x1,j*6)],(111,114,115),.065)
        for sign in [-1,1]:
            for y,offset in [(-10.,0.),(40.,2.),(76.,1.)]:
                # Ground marks, dark tire paths and worn lead-ins. These indices
                # identify synthetic positions only, not current gate procedures.
                v=y+offset
                for _ in range(24):
                    x=sign*rng.uniform(42,81)
                    t=v+rng.choice([-1,1])*rng.normal(3.8,.65)
                    g=int(rng.uniform(108,145))
                    line([(x,t),(x+sign*rng.uniform(2,12),t+rng.normal(0,.11))],(g-2,g,g+1),rng.uniform(.05,.25))
                for k in range(3):
                    x=sign*(37+5*k)
                    line([(x,v-1.8),(x,v+1.8)],yellow,.21)
                for d in [-1,1]:
                    seq=[(sign*34,v+d*6),(sign*44,v+d*6),(sign*53,v+d*17),(sign*71,v+d*17),(sign*80,v+d*10)]
                    line(seq,(63,65,190),.26)
                    dash(np.array(seq[-1]),[sign*80,v],white,.19,2.)
                q=[(sign*36,v),(sign*88,v)]
                line(q,dark,.57)
                line(q,yellow,.23)
                for s in (-1,1):
                    arc=np.linspace(0,np.pi/2,25)
                    arc_pts=[(sign*(88+13*np.sin(a)),v+s*13*(1-np.cos(a))) for a in arc]
                    line(arc_pts,dark,.57)
                    line(arc_pts,yellow,.22)
            for x in (24.,30.):
                line([(sign*x,-25),(sign*x,108)],white,.21)
            dash([sign*27,-25],[sign*27,108],white)
            for j in range(-24,94,9):
                line([(sign*17,j),(sign*23,j)],white,.13)
            line([(sign*101,-42),(sign*101,109)],dark,.57)
            line([(sign*101,-42),(sign*101,109)],yellow,.24)
        for q in [[(-24,-25),(24,-25)],[(-30,-31),(30,-31)]]:
            line(q,white,.21)
        for i in [-1,1]:
            line([(i*30,-25),(i*30,-31)],white,.21)
            t=np.linspace(0,np.pi/2,40)
            q=[(i*(72+29*np.cos(a)),-42-29*np.sin(a)) for a in t]
            line(q,dark,.58)
            line(q,yellow,.22)
        line([(-72,-71),(72,-71)],dark,.58)
        line([(-72,-71),(72,-71)],yellow,.22)
    else:
        # Surrounding drives from the local ortho, stair-step curbs softened below.
        lot=[(-122,43),(-62,63),(-23,-46),(-80,-66)]
        poly(lot,(100,101,103))
        for a,b in zip(lot,lot[1:]+lot[:1]):line([a,b],(161,165,167),.26)
        line([(-66,-89),(-84,-37),(-107,28),(-112,55),(-119,57)],(113,115,116),5.9)
        line([(-164,43),(-138,51),(-119,57),(-72,73),(-55,74),(-37,62),(-21,56),(6,48),(19,42),(27,25),(29,-4),(29,-34),(17,-58),(-12,-73),(-68,-85)],(147,156,159),3.)
        for x in range(12):
            p=np.array([-74.,-56.])+x*np.array([2.85,.98])
            for d in (0.,16.):
                a=p+[-.33*d,.945*d]
                line([a,a+[-1.86,5.3]],white,.13)
        for a,b in [((-99,30),(-77,38)),((-77,38),(-66,8)),((-66,8),(-88,0))]:
            line([a,b],(170,172,169),1.45)
        for x,y in [(65,87),(86,107),(105,93),(88,68)]:
            box(x-3.8,y-3.8,x+3.8,y+3.8,(156,162,160))
        line([(0,65),(24,76),(49,82),(86,88)],(148,158,164),3.1)
    # Keep terrain-zone borders and the low-frequency measured surface intact.
    for y in range(0,h,96):
        row=canvas[y:y+96]
        bg=base[y:y+96]
        u=np.minimum(np.arange(w),np.arange(w)[::-1])[None,:]
        v=np.minimum(np.arange(y,y+len(row)),h-1-np.arange(y,y+len(row)))[:,None]
        a=np.clip((np.minimum(u,v)-230)/90.,0,1).astype('f')[:,:,None]
        a*=np.any(row!=bg,axis=2)[:,:,None]
        shifts=rng.normal(0,5.1,row.shape[:2]).astype('f')[:,:,None]
        row[:]=np.clip(bg*(1-.91*a)+(row+shifts)*(.91*a),0,255)
    return canvas

def bake(parent,origin,glb,detail,meta):
    for name,sets in detail.items():
        center,w,h=patches[name]
        pitch=.1
        p,idx=np.unique(np.vstack(sets).reshape(-1,3),axis=0,return_inverse=True)
        uv=(p[:,:2]-center)*[1/(w*pitch),-1/(h*pitch)]+.5
        assert uv.min()>0 and uv.max()<1
        delta=center-origin
        matrix=np.array([[.2,0,2048+2*delta[0]-w*.1-.4],[0,.2,1536-2*delta[1]-h*.1-.4]])
        img=cv2.warpAffine(parent,matrix,(w,h),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
        tex=paint(img,name,center)
        cv2.imencode('.png',cv2.resize(tex,(w//3,h//3),interpolation=cv2.INTER_AREA))[1].tofile(ROOT/f'Results/Landmarks/{name}.png')
        key='surface_field_'+name+'.glb'
        meta.append(dict(file=key,center=list(center),shape=[h,w],pitch=pitch,faces=len(idx)//3))
        yield glb(key,p,idx.reshape(-1,3),uv,tex)
