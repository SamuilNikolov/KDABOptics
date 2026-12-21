"""Sample angular resolution from realized, archived six-lens calibration.

Point directions at infinity. The pupil offsets vanish in this limit. This is
a lens geometry calculation only. No truth or labels feed the image tracker.
"""
from airport_score import groups,out,read_json,save_json,np
from fisheye_gallery import Plate,pale,ink,teal,gold
from optics import lens_from_record
from PIL import Image,ImageColor
import csv

styles={0:'#753140',230:'#293e60',190:'#375f83',150:'#378f9b',135:'#51b4ae',46:'#f1a651',30:'#ffde86'}
views={'ring':'Uniform 135°','approach':'Approach','sector':'Sector','split':'Split','opposed':'Opposed'}
def summarize(cal):
    keys=[f'cam{i}' for i in range(6)]
    eyes=[cal['cameras'][k] for k in keys]
    assert all(not c['focal_override_px'] and c['k']==[0]*4 for c in eyes)
    fov=np.array([q['fov'] for q in eyes])
    forward=np.array([q['forward'] for q in eyes])
    np.testing.assert_allclose(np.linalg.norm(forward,axis=1),1,atol=1e-8)
    az=np.arctan2(forward[:,0],forward[:,1])
    el=np.arcsin(forward[:,2])
    degrees=[(i,float(np.degrees(a)%360),float(np.degrees(b)),float(f),1024/float(f))
             for i,(a,b,f) in enumerate(zip(az,el,fov,strict=True))]
    # Midpoints of quarter degree cells, true bearings increase to the right.
    a=np.radians(np.arange(.125,360,.25))[None,:]
    e=np.radians(np.arange(89.875,-4,-.25))[:,None]
    vec=np.stack([np.sin(a)*np.cos(e),np.cos(a)*np.cos(e),np.broadcast_to(np.sin(e),(len(e),a.size))],axis=-1)
    incidence=np.degrees(np.arccos(np.clip(vec@forward.T,-1,1)))
    covered=incidence<=fov/2
    # Cross-check with full camera projection. Avoid points exactly on the disk boundary.
    test=vec[::17,::43]
    for i in range(6):
        lens=lens_from_record(cal,i)
        uv,valid=lens.project(test*1e5+lens.eye)
        assert np.array_equal(valid,covered[::17,::43,i])
        r=np.linalg.norm(uv-lens.center,axis=2)
        np.testing.assert_allclose(r,incidence[::17,::43,i]*1024/fov[i],atol=.0001)
    second=np.partition(np.where(covered,fov,999),1,axis=2)[:,:,1]
    second[second==999]=0
    margin=np.partition(fov*.5-incidence,-2,axis=2)[:,:,-2]
    assert np.all((margin>=0)==(second>0))
    weights=np.broadcast_to(np.cos(e),second.shape)
    classes={int(f):float(weights[second==f].sum()/weights.sum()) for f in np.unique(second)}
    assert abs(sum(classes.values())-1)<1e-10
    return degrees,second,classes,float(margin.min())

def draw():
    b=Plate(1776,1548)
    b.head('Where do two cameras resolve the most detail?',
        'Each color gives the radial pixels per degree in the second finest view. Horizontal axis shows true bearing. Elevation runs from −4° to directly overhead.')
    for j,(f,color) in enumerate(styles.items()):
        x=34+246*j
        b.d.rectangle((x,145,x+31,166),color)
        b.word(x+44,145,(f'{1024/f:.1f}   /   {f}°' if f else 'Fewer than two'),18,ink,True)
    body={}
    with (out/'Sky.csv').open('w',newline='') as fp:
        w=csv.writer(fp)
        w.writerow(['layout','camera','bearing_true_deg','pitch_deg','full_fov_deg','radial_px_per_deg'])
        for row,(name,label) in enumerate(views.items()):
            cal=read_json(groups['high'][name]/'00.json')['calibration']
            assert cal['edge']==1024
            points,kinds,classes,margin=summarize(cal)
            if name=='ring':assert 2.49<margin<2.65
            if name in ('split','opposed'):assert margin>=4.9999
            for point in points:w.writerow([name,*point])
            body[name]=dict(sample_min_margin_deg=margin,area_fractions_by_fov=classes,pointings=points)
            print(name,round(margin,3),classes,flush=True)
            y=224+row*236
            x=321
            b.word(34,y+15,label,23,ink,True)
            b.word(34,y+66,f'{margin:.1f}° minimum margin',17,pale)
            area=sum(v for f,v in classes.items() if 0<f<90)*100
            b.word(34,y+108,f'{area:.2f}% in two narrow',17,teal)
            b.word(34,y+137,'views below 90° FOV',17,teal)
            rgb=np.empty((*kinds.shape,3),dtype='uint8')
            for f in classes:rgb[kinds==f]=ImageColor.getrgb(styles[f])
            b.photo(Image.fromarray(rgb),x,y,1404,188)
            for deg in (0,60,120,180,240,300,360):
                j=x+round(deg*1404/360)
                for v in range(y,y+187,10):b.d.line((j,v,j,v+3),'#9ab8cc',1)
                b.word(j,y+195,f'{deg}°',15,pale,anchor='mt')
            for d in (0,45,90):
                j=y+(90-d)*2
                b.word(x-9,j,f'{d}°',16,pale,anchor='rm')
                if d==0:
                    for v in range(x,x+1401,10):b.d.line((v,j,v+4,j),'#ebf2f7')
            for i,a,e,f,px in points:
                if e< -4:continue
                cx=x+round(a*1404/360)
                cy=y+round((90-e)*2)
                b.d.ellipse((cx-4,cy-4,cx+4,cy+4),'#0a1824',ink,1)
    b.word(34,1420,'Rings mark optical axes in the plotted band. The dashed line is the horizon. Narrow-field coverage is weighted by solid angle over this band.',18,ink)
    b.word(34,1461,'Margin is the smallest second-view clearance from a lens rim on a 0.25° grid. A negative value means gaps. The vertical scale is compressed.',17,pale)
    b.word(34,1498,'This uses the realized lens axes and nominal 1024 px equidistant mapping. It excludes distance, optical losses, source resolution, obstructions and tracking.',17,pale)
    save_json(out/'Sky.json',body)
    b.im.save(out/'Sky.png')
if __name__=='__main__':draw()
