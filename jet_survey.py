"""Cross-check material regions against articulated jet mesh geometry in cm."""
from sitegeo import ROOT,np,save_json
from collections import defaultdict
from PIL import Image,ImageDraw
import cv2
out=ROOT/'Results/JetReview'

def read(key):
    obj=ROOT/f'SourceAssets/Articulated/{key}/{key}_Body.obj'
    groups=defaultdict(list);v=[];uv=[]
    for row in obj.read_text().splitlines():
        if row.startswith('v '):v.append(list(map(float,row.split()[1:])))
        if row.startswith('vt '):uv.append(list(map(float,row.split()[1:])))
        if row.startswith('usemtl '):name=row.split()[1]
        if row.startswith('f '):
            poly=[list(map(int,j.split('/')[:2])) for j in row.split()[1:]]
            groups[name].extend([poly[0],poly[i],poly[i+1]] for i in range(1,len(poly)-1))
    return np.array(v),np.array(uv),{k:np.array(f)-1 for k,f in groups.items()}

def run(key):
    points,uv,groups=read(key)
    w,h=1780,520
    print(key,points.shape,len(uv))
    screen=np.round((points[:,[0,2]]*[1,-1]+[2160,1250])*.4).astype('i4')
    summary={}
    board=Image.new('RGB',(w,h+41),'#111924')
    d=ImageDraw.Draw(board)
    palette=['#68bcd0','#ec7143','#7cd29a','#d8bc6a','#ca86dd','#5f7eee','#9dba43']
    def info(p):
        return [p.min(axis=0).round(2).tolist(),p.max(axis=0).round(2).tolist()]
    order=[]
    for i,(k,indices) in enumerate(groups.items()):
        indices=indices[:,:,0]
        tri=points[indices]
        summary[k]=dict(n=len(indices),bounds=info(tri.reshape(-1,3)))
        print(k,summary[k])
        for face,y in zip(indices,tri[:,:,1].mean(1)):
            order.append((float(y),i,face.tolist()))
        d.rectangle((10+240*i,h,25+240*i,h+15),fill=palette[i])
        d.text((34+240*i,h),k,fill='#eeeeee')
    image=np.array(board)
    for y,i,f in sorted(order):
        if y<0:continue
        cv2.fillConvexPoly(image,screen[f],tuple(bytes.fromhex(palette[i][1:])))
    board=Image.fromarray(image);d=ImageDraw.Draw(board)
    for x in range(-2100,2101,100):
        xy=round((x+2160)*.4)
        d.line((xy,h-23,xy,h-42),fill='#90a1aa')
        d.text((xy,h-20),str(x),fill='#d0d2d7',anchor='mt')
    board.save(out/(key+'Map.png'))
    save_json(out/(key+'Regions.json'),summary)
if __name__=='__main__':
    out.mkdir(exist_ok=True,parents=True)
    for key in ['B739','A320neo']:run(key)
