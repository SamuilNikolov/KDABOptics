"""Arrange unmodified simulator frames with their embedded attribution."""
from PIL import Image,ImageDraw
from runway_gallery import base,font
from sitegeo import ROOT,read_json,save_json,np
from zipfile import ZipFile,ZIP_DEFLATED

def rows(dest,title,subtitle,data):
    edge=1102
    grid=[]
    for labels,paths in data:
        imgs=[Image.open(base/p).convert('RGB') for p in paths]
        assert all(im.width==edge for im in imgs)
        grid.append((max(i.height for i in imgs)+96,labels,imgs))
    canvas=Image.new('RGB',(edge*2+94,159+sum(h for h,*_ in grid)),'#0b151d')
    d=ImageDraw.Draw(canvas)
    d.text((32,17),title,font=font(44,True),fill='white')
    d.text((32,84),subtitle,font=font(25),fill='#acc4cf')
    y=139
    for h,labels,imgs in grid:
        for x,label,img in zip([32,62+edge],labels,imgs):
            d.text((x,y),label,font=font(29,True),fill='#a9ddce')
            canvas.paste(img,(x,y+51))
        y+=h
    canvas.save(base/dest)

def comparison():
    rows('Trees.png','MicaPlex   /   Sight lines across the airfield',
         'Identical camera positions, lens settings and replay times. The runway uses the local surface in both versions.',
         [((label+'    /    Original local scenery',label+'    /    Hybrid scenery'),
           ('Local/'+name+'.png','Focused/'+name+'.png')) for label,name in
          [('Diamond DA42','03_DA42_Detail'),('Boeing 737-900ER','00_B739_Context'),('Airbus A320neo','06_A320neo_Detail')]])

def paired():
    from runway_gallery import labels
    shots=read_json(base/'Focused/Shots.json')
    data=[]
    for index in (0,3,6):
        shot=shots[index]
        prefix=f"Focused/{index:02d}_{shot['subject']}_"
        left=labels[shot['subject']]+'    /    24° context'
        right=f"{shot['field']:g}° inspection    /    {shot['range_m']/1000:.2f} km    /    +{shot['after_liftoff']:.1f} s"
        data.append(((left,right),(prefix+'Context.png',prefix+'Detail.png')))
    rows('Rooftop.png','MicaPlex   /   Two views of each departure',
         'Simulated aircraft from the KDAB replay. Each row pairs two synchronized rooftop cameras. Times are relative to liftoff.',data)

def weather():
    rows('Light.png','MicaPlex   /   One departure in three conditions',
         'Boeing 737-900ER at 1.34 km. Same replay time and rooftop pose for each pair. Simulated June 21, 2026.',
         [((t+'    /    8° lens',t+'    /    24° lens'),
           ('Survey/'+key+'_Detail.png','Survey/'+key+'_Context.png')) for key,t in
          [('Morning','12:45 UTC    Morning'),('Shower','17:15 UTC    Rain'),('LateSun','23:09 UTC    Late sun')]])

def survey_check():
    survey=read_json(base/'Survey/Survey.json')
    lighting=read_json(base/'Survey/Lighting.json')
    shots=read_json(base/'Focused/Shots.json')
    assert set(survey)=={'Airport','Approach'}
    assert set(lighting)=={'Morning','Shower','LateSun'}
    for v in [*survey.values(),*lighting.values()]:
        assert v['progress']>=99.99 and v['meshes']>0 and 'Google' in v['credits']
    for label,s in lighting.items():
        assert s['subject']==shots[0]['subject'] and s['seconds']==shots[0]['seconds']
        for k in ('enu','forward','right','up','fov'):
            assert np.allclose(s['camera'][k],shots[0]['camera'][k],rtol=0,atol=1e-5)
        for suffix in ('Detail','Context'):
            with Image.open(base/f'Survey/{label}_{suffix}.png') as image:
                image.verify()
    for label,s in survey.items():
        assert s['position_error_m']<.02
        with Image.open(base/f'Survey/{label}.png') as image:
            image.verify()
    assert survey['Airport']['camera']['forward'][2]<-.9999
    assert lighting['Shower']['controls']['rain']>0
    save_json(base/'Survey/Validation.json',dict(
        cameras_match_replay=True,lighting_passes=list(lighting),
        max_command_to_render_error_m=max(v['position_error_m'] for v in survey.values()),
        note='Internal position check only. Ground survey error is unknown.'))

def bundle():
    target=base/'KDAB_Hybrid_Views.zip'
    keep=[ROOT/'HYBRID.md',ROOT/'WEATHER.md']+[base/name for name in ('README.md','Inset.png','Inset.json','Grove.json','Materials.json','Trees.png','Light.png','Rooftop.png')]
    for sub in ['Focused','Survey']:
        keep+=sorted(p for p in (base/sub).iterdir() if p.suffix in ['.png','.json'])
    with ZipFile(target,'w',ZIP_DEFLATED,compresslevel=1) as z:
        for path in keep:
            z.write(path,path.relative_to(ROOT))
    with ZipFile(target) as z:
        assert z.testzip() is None and len(z.namelist())==len(keep)
        print(len(keep),'files',target.stat().st_size,'bytes')

if __name__=='__main__':
    survey_check()
    paired()
    comparison()
    weather()
    bundle()
