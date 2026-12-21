"""Use matched Unreal frames and actual Cesium vertex data for local foliage checks."""
from sitegeo import ROOT,np,read_json,save_json
from PIL import Image,ImageDraw,ImageFont
from audit_tiles import out,inspect
from field_surface import boundary
import cv2,hashlib

folder=ROOT/'Results/Canopy'
def positions():
    p,f,u,image,count=inspect(out/'groves.glb')
    assert count==1
    n=len(p)//8
    # Both cross planes for a single tree have the same base and top.
    pix=p[:n*4].reshape(-1,4,3)
    q=pix.mean(1)
    return q,pix[:,2,2]-pix[:,0,2]

def map_field():
    q,h=positions()
    img=np.array(Image.open(ROOT/'Results/FieldRGB.png').convert('RGB'))
    assert img.shape[:2]==(1152,1536)
    ij=(q[:,:2]*[1,-1]*.375+[768,576]).round().astype('i')
    polygon=np.zeros(img.shape[:2],'uint8')
    cv2.fillPoly(polygon,[boundary.astype('i')],1)
    roi=np.all((ij>=0)&(ij<[1536,1152]),axis=1)
    xy=ij[roi]
    xy=xy[polygon[xy[:,1],xy[:,0]]==1]
    cv2.polylines(img,[boundary.astype('i')],True,(245,230,190),1)
    for x,y in xy:cv2.circle(img,(x,y),3,(255,67,50),1,cv2.LINE_AA)
    print(len(xy),'inside broad field mask')
    Image.fromarray(img).save(folder/'Markers.png')

def compare():
    sheet=Image.new('RGB',(1570,1026),'#102131')
    draw=ImageDraw.Draw(sheet)
    def write(x,y,s,size=18,c='white'):
        draw.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf',size),fill=c)
    write(24,17,'MicaPlex   /   Near-field foliage',28)
    write(24,64,'Original cutouts',18,'#c7d5de')
    write(797,64,'Curved leaf clusters',18,'#86eaca')
    metrics={}
    for j,(name,box) in enumerate([('Runway',(0,742,760,1042)),('Lab',(221,778,981,1078)),('Storage',(720,463,1480,763))]):
        imgs=[Image.open(path).convert('RGB').crop(box) for path in [folder/(name+'-prior.png'),ROOT/f'Results/Capture/{name}.png']]
        arr=[np.array(im,dtype='f') for im in imgs]
        diff=np.abs(arr[0]-arr[1]).mean(2)
        metrics[name]=dict(changed=int((diff>8).sum()),pixels=int(diff.size),mean_absolute_change=float(diff.mean()))
        for i,im in enumerate(imgs):
            sheet.paste(im,(24+773*i,102+307*j))
    sheet.save(folder/'Review.png')
    report=read_json('Results/vegetation.json')
    assert report['crowns']==414 and report['top_error_m']<1.e-4
    assert hashlib.sha256((out/'branches.glb').read_bytes()).hexdigest()=='11fb348eeb805f0cc1ce83d61750317bbdf181b2dc0d0221ca2ceedf3cec9eae'
    assert metrics['Runway']['changed']>500
    save_json(folder/'review.json',dict(geometry=report,crop_changes=metrics))
    print(metrics)

if __name__=='__main__':
    import sys
    if '--map' in sys.argv:map_field()
    else:compare()
