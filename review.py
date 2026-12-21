"""Build lossless review sheets without changing the raw render files."""
from optics import *
from PIL import ImageFont
cap=ROOT/'Results/Capture'
for name,keys in [('Fleet',['C172P','DA42','DA62','B739','A320neo']),('Faces',['face'+str(i) for i in range(6)])]:
    paths=[cap/(key+'.png') for key in keys]
    for path in paths:
        a=np.asarray(Image.open(path).convert('RGB'))
        print(path.stem,a.shape,np.percentile(a,[1,50,99]),round(float(a.std()),2))
    if name=='Faces':contact(paths,ROOT/'Results'/(name+'.png'),edge=360)

def typeface(size,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/'+('segoeuib' if bold else 'segoeui')+'.ttf',size)

fleet=Image.new('RGB',(1640,994),'#101b25')
ink=ImageDraw.Draw(fleet)
ink.text((22,18),'KDAB    /    Aircraft at MicaPlex',font=typeface(31,True),fill='white')
ink.text((22,64),'Unreal inspection views at different distances. Dimensions refer to the full-size simulated models.',font=typeface(19),fill='#c6d1db')
aircraft={v['id']:v['dimensions'] for v in read_json('Data/scene.json')['aircraft']}
for i,(key,title) in enumerate([('C172P','Cessna 172P'),('DA42','Diamond DA42'),('DA62','Diamond DA62'),
                                ('A320neo','Airbus A320neo'),('B739','Boeing 737-900'),('Crosswind','KDAB    /    Runway 34')]):
    x,y=22+i%3*538,113+i//3*436
    frame=Image.open(cap/f'{key}.png').convert('RGB')
    half=768 if i==5 else 474
    height=round(half*340/520)
    roi=(768-half,768-height,768+half,768+height)
    fleet.paste(frame.crop(roi).resize((520,340),Image.Resampling.LANCZOS),(x,y))
    ink.text((x,y+350),title,font=typeface(21,True),fill='#84dacc')
    if i==5:description='Local Cesium 3D Tiles    /    Reconstructed surface'
    else:
        length,span,h=aircraft[key]
        description=f'{length:.2f} m length     /     {span:.2f} m span     /     {h:.2f} m height'
    ink.text((x,y+384),description,font=typeface(17),fill='#c6d1db')
fleet.save(ROOT/'Results/Fleet.png')

board=Image.new('RGB',(1440,1016),(19,29,38))
draw=ImageDraw.Draw(board)
for i,(key,title) in enumerate([('Airfield','KDAB  /  airfield looking west'),('Campus','MicaPlex  /  research campus'),
                                ('WestRoof','Rooftop  /  toward main apron'),('Runway','Rooftop  /  toward 07R')]):
    x,y=720*(i%2),508*(i//2)
    frame=Image.open(cap/f'{key}.png').convert('RGB')
    assert frame.size==(1536,1536) and np.asarray(frame).std()>10
    board.paste(frame.crop((0,268,1536,1268)).resize((720,469),Image.Resampling.LANCZOS),(x,y+35))
    draw.text((x+12,y+10),title,fill='white')
board.save(ROOT/'Results/Site.png')
