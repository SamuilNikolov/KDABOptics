"""Build reversible exterior-only variants from the local FlightGear sources.

Preserve the source licensing in Fleet. Generate new UVs for the Diamond demonstrator
and restore missing twin-engine geometry. Skip all simulator prop-disc geometry.
"""
from mesh_audit import *
from PIL import Image,ImageDraw
from scenario import models
import shutil
class Exterior:
    def __init__(self,key,index_only=False):
        self.key=key
        self.index_only=index_only
        self.origin={}
        self.v,faces,groups,self.uv=parts(key)
        self.v=self.v.tolist()
        self.name='Lab'+key
        self.root=ROOT/'SourceAssets/Optical'/self.name
        self.root.mkdir(exist_ok=True,parents=True)
        source=ROOT/'SourceAssets'/paths[key]
        if key=='C172P':source=ROOT/'SourceAssets/Fleet/C172P/C172P.obj'
        for file in ([] if index_only else source.parent.iterdir()):
            if file.suffix.lower() in ('.png','.xml') or file.name=='LICENSE':
                shutil.copy2(file,self.root/file.name)
        self.mtl=source.with_suffix('.mtl').read_text()
        for name,value in [('Tire','.017 .018 .023'),('Hub','.48 .53 .6'),('Prop','.03 .035 .045'),
                ('Gold','.93 .59 .08'),('Blue','.025 .090 .20')]:
            self.mtl+=f'\nnewmtl {name}\nKd {value}\nNs 44\nd 1\nillum 2\n'
        self.faces={}
        if key in ('C172P','DA42','B739'):
            self.uv=[f'vt {a.split()[1]} {1-float(a.split()[2]):.8f}' for a in self.uv]
        if key=='DA62' and not index_only:
            self.stripe()
        for i,label,start,count,lo,hi,mat in groups:
            self.part=i
            if key=='DA62' and label=='transparent_prop':continue
            if key=='DA42' and label=='transparent2':continue
            if key=='C172P' and (i in [24,25,26] or label in ('FastProp','transparent','DefaultWhite.004','blockers_mat','Hotspot','Hotspot.001')):continue
            if key=='B739' and i in [9,10]:continue
            if key=='DA42' and i in [18,19]:mat='Prop'
            if key=='DA42' and i in [14,15]:mat='Blue'
            if key=='DA42' and i in [34,35,36]:mat='Tire'
            if key=='DA62' and i in [10,12,13]:mat='Tire'
            if key=='DA62' and i==6:mat='Blue'
            if key=='C172P' and label=='wheel_mat':mat='Tire'
            if key=='C172P' and label=='jet-black':mat='Prop'
            if key=='DA62' and i in [2,5,14,29]:mat='Demonstrator'
            if key=='DA62' and i in [0,1,4]:mat='Blue'
            for row in faces[start:start+count]:
                pairs=[tuple(int(q) for q in part.split('/')[:2]) for part in row.split()[1:]]
                if mat=='Demonstrator':
                    coords=[]
                    for k,uv in pairs:
                        x,y,z=self.v[k-1]
                        self.uv.append(f'vt {(x+460)/920:.8f} {1-z/282:.8f}')
                        coords.append((k,len(self.uv)))
                    pairs=coords
                self.face(mat,pairs)
                if key=='DA62' and i in [6,19]:
                    mirror=[]
                    for k,idx in reversed(pairs):
                        a,b,h=self.v[k-1]
                        self.v.append((a,-b,h))
                        mirror.append((len(self.v),idx))
                    self.face(mat,mirror)
        if key=='DA62':self.restore_twin()
    def stripe(self):
        # Side projection along the longitudinal axis, metre-scale composite paint bands.
        tex=Image.new('RGB',(2048,640),(234,239,241))
        draw=ImageDraw.Draw(tex)
        for i in range(tex.width):
            x=i/2048
            y=640-int((136-15*np.sin(x*4.5)+111*max(x-.72,0)**1.3*3.8)*640/282)
            draw.line((i,y,i,639),fill=(32,59,91))
            draw.line((i,y-8,i,y-4),fill=(212,162,55))
            draw.line((i,y+4,i,y+6),fill=(79,127,165))
        tex.save(self.root/'DiamondPaint.png')
        self.mtl+='\nnewmtl Demonstrator\nKd 1 1 1\nmap_Kd DiamondPaint.png\nd 1\nillum 2\n'
    def face(self,mat,pairs):
        self.origin.setdefault(mat,[]).append(self.part)
        self.faces.setdefault(mat,[]).append('f '+' '.join(f'{i}/{j}' for i,j in pairs))
    def ring(self,mat,coords):
        first=len(self.v)+1
        self.v.extend(coords)
        self.face(mat,[(i,1) for i in range(first,len(self.v)+1)])
    def tube(self,a,b,r,mat):
        a,b=np.array(a),np.array(b)
        axis=(b-a)/np.linalg.norm(b-a)
        u=np.cross(axis,[0,1,0] if abs(axis[1])<.98 else [1,0,0])
        u/=np.linalg.norm(u);v=np.cross(axis,u)
        angles=np.arange(18)*np.pi/9
        circle=r*(np.outer(c(angles),u)+np.outer(s(angles),v))
        for q,t in zip(circle,np.roll(circle,-1,axis=0)):self.ring(mat,[a+q,a+t,b+t,b+q])
        self.ring(mat,list(a+circle[::-1]));self.ring(mat,list(b+circle))
    def restore_twin(self):
        for sign in [-1,1]:
            self.part='RotorL' if sign<0 else 'RotorR'
            center=np.array([-273,sign*173,136])
            for phi in np.arange(3)*2*np.pi/3+sign*.27:
                radial=np.array([0.,c(phi),s(phi)])
                across=np.array([0.,-s(phi),c(phi)])
                rings=[]
                for r,w,sweep in [(6,5,0),(24,7,1),(52,6,2),(80,4.8,5),(89,4,7),(94,2.5,8),(95,.5,9)]:
                    beta=np.radians(36-28*r/95)
                    tangent=across*c(beta)+np.array([s(beta),0,0])
                    normal=np.cross(radial,tangent)
                    a=center+radial*r+across*sweep
                    sec=np.arange(10)*np.pi/5
                    rings.append(a+np.outer(w*c(sec),tangent)+np.outer(.14*w*s(sec),normal))
                for idx,(l,h) in enumerate(zip(rings,rings[1:])):
                    for i in range(10):
                        j=(i+1)%10
                        self.ring('Prop' if idx<4 else 'Gold',[l[i],l[j],h[j],h[i]])
            self.part='MainL' if sign<0 else 'MainR'
            self.tube([-116,sign*130,20],[-121,sign*165,102],4.1,'Hub')
            self.tube([-116,sign*130,20],[-116,sign*148,20],8.,'Hub')
            self.tube([-128,sign*146,58],[-176,sign*164,96],1.4,'Hub')
        self.part='Nose'
        self.tube([-302,-7,21],[-302,7,21],8,'Hub')
        self.tube([-302,7,21],[-318,7,101],3.1,'Hub')
        self.tube([-302,-7,21],[-318,-7,101],3.1,'Hub')
    def save(self):
        # Compact referenced vertices and retain the dimensioned base plane.
        used=sorted({int(q.split('/')[0]) for rows in self.faces.values() for row in rows for q in row.split()[1:]})
        mapping={index:i+1 for i,index in enumerate(used)}
        a=np.array(self.v)[np.array(used)-1]
        size=np.array(models[self.key][1])*100.
        b=a.min(0);d=a.max(0)
        center=(b+d)*.5;center[2]=b[2]
        print(self.name,len(a),'envelope before fitting (cm)',d-b,'groups',len(self.faces))
        a=(a-center)*size/(d-b)
        with (self.root/(self.name+'.obj')).open('w') as stream:
            stream.write(f'# FlightGear derivative, retain GPL notices\nmtllib {self.name}.mtl\no {self.name}\n')
            for x,y,z in a:stream.write(f'v {x:.6f} {y:.6f} {z:.6f}\n')
            stream.writelines(line+'\n' for line in self.uv)
            for mat,rows in self.faces.items():
                stream.write('usemtl '+mat+'\n')
                for row in rows:
                    refs=[q.split('/') for q in row.split()[1:]]
                    stream.write('f '+' '.join(str(mapping[int(k)])+'/'+uv for k,uv in refs)+'\n')
        (self.root/(self.name+'.mtl')).write_text(self.mtl)
if __name__=='__main__':
    for key in ['DA62','DA42','C172P','B739']:Exterior(key).save()
