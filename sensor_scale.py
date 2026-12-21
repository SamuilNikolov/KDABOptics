"""Same instant, same aircraft, five physical sensor views with equal-size pixel crops."""
from depth_stills import Fleet,ROOT,OUT,read,load_eye,axes,Image,ImageDraw,font,lens_from_record,np,export
def study(tag='B_speed6_1024_1'):
    path=ROOT/tag/'00_B739_paired'
    test=read(path/'trial.json')
    assert test['edge']==1024 and test['actor']=='B739' and len(test['lenses'])==6
    fleet=Fleet()
    rec=dict(edge=test['edge'],cameras=test['lenses'],eyes={str(i):dict(file=f'Camera{i}.png') for i in range(6)})
    pose=fleet.at(fleet.event('B739','liftoff')+6.8)['B739']
    rot=axes(*pose[3:])
    center=pose[:3]+rot[2]*4.7
    tips=center+np.array([-17.9,0.,17.9])[:,None]*rot[1]
    page=Image.new('RGB',(1080,1240),'#10181f')
    draw=ImageDraw.Draw(page)
    def label(x,y,s,size=18,color='#c0cdd6',strong=False):
        draw.text((x,y),s,font=font(size,strong),fill=color)
    label(30,19,'MicaPlex   /   737-900ER departure',33,'white',True)
    label(30,71,'One simulated instant at 1,339 m slant range. Projected wingspan is calculated from the aircraft pose.')
    label(30,118,'LENS AND SENSOR',15,'#94dacb',True)
    label(348,118,'FULL VIEW',15,'#94dacb',True)
    label(702,118,'NATIVE 320 × 176 PIXEL CROP',15,'#94dacb',True)
    rows=[]
    for i in [0,1,5,2,3,4]:
        lens=lens_from_record(rec,i,True)
        uv,inside=lens.project(tips)
        if not inside.all():
            assert i==4
            continue
        span=np.linalg.norm(uv[0]-uv[2])
        x,y=np.rint(uv[1]).astype(int)
        arr=load_eye(path,rec,str(i))
        section=arr[y-88:y+88,x-160:x+160]
        assert section.shape==(176,320,3)
        img=Image.fromarray(arr[:,:,::-1])
        img.thumbnail((314,176),Image.Resampling.LANCZOS)
        top=166+200*len(rows)
        name=['Equidistant','Rectilinear','Equisolid'][lens.model]
        fit=['circle','width','diagonal'][lens.spec['fit']]
        label(30,top+22,f"{lens.spec['fov']:g}°   {name}",23,'white',True)
        label(30,top+64,f'{lens.w} × {lens.h}   /   {fit} fit')
        label(30,top+100,f'{span:.1f} px across wings',19,'#94dacb',True)
        page.paste(img,(348+(314-img.width)//2,top))
        page.paste(Image.fromarray(section[:,:,::-1]),(702,top))
        rows.append(dict(eye=i,angle=lens.spec['fov'],law=name,width=lens.w,height=lens.h,fit=fit,span_px=round(span,2),x=x,y=y))
    assert len(rows)==5
    credit=test['maps']
    lines=['']
    for word in credit.split():
        if font(14,True).getlength(lines[-1]+' '+word)>1010:lines.append('')
        lines[-1]+=' '+word
    for j,line in enumerate(lines):
        assert 1175+j*22+21<page.height
        label(26,1175+j*22,line,14,'white',True)
    page.save(OUT/'SensorScale.png')
    export('sensor_scale.csv',rows)
    return rows
if __name__=='__main__':print(study())
