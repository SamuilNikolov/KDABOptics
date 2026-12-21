"""Pixel-level check of projected anchors. Overlays never enter the image stream."""
from optics import *
g=read_json('Results/geometry.json')
spec=read_json('Data/rig.json')
root=ROOT/'Results'
cam=Image.open(root/'Capture/cam0.png').convert('RGB')
names=['C172P','DA42','DA62','A320neo','B739']
sheet=Image.new('RGB',(5*250,305),(18,25,33))
draw=ImageDraw.Draw(sheet)
for j,n in enumerate(names):
    target=g['cam0']['targets'][n]
    x,y=np.rint(target['gear_anchor_px']).astype(int)
    crop=cam.crop((x-60,y-60,x+60,y+60)).resize((240,240),Image.Resampling.NEAREST)
    u=250*j+5
    sheet.paste(crop,(u,5))
    for i in [-1,1]:
        draw.line((u+120+13*i,125,u+120+22*i,125),fill='#f7af32',width=2)
        draw.line((u+120,125+13*i,u+120,125+22*i),fill='#f7af32',width=2)
    draw.text((u+5,253),f"{n}    {target['range_m']:.0f} m",fill='white')
    draw.text((u+5,274),f"cam0   ({x}, {y})   2x",fill='#a4bdca')
sheet.save(root/'Registration.png')
