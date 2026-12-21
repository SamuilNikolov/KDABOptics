"""Matched UE renders only. No painting, retouching or changed projection."""
from PIL import Image,ImageDraw,ImageFont
from sitegeo import ROOT,np
cap=ROOT/'Results/Capture'
def board(name,pairs,top,bot,width,title,subtitle):
    height=round(width*(bot-top)/1536)
    header=115
    stride=height+55
    sheet=Image.new('RGB',(width*2+70,header+len(pairs)*stride+20),'#101b25')
    pen=ImageDraw.Draw(sheet)
    def text(x,y,txt,size=18,bold=False,color='white'):
        font='segoeuib' if bold else 'segoeui'
        pen.text((x,y),txt,font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',size),fill=color)
    text(26,20,title,31,True)
    text(26,69,subtitle,19,False,'#c1d1de')
    for j,row in enumerate(pairs):
        for i,(key,label) in enumerate(row):
            im=Image.open(cap/(key+'.png')).convert('RGB')
            assert im.size==(1536,1536) and np.std(np.array(im))>12
            x=26+(width+18)*i
            y=header+j*stride
            text(x,y,label,18,True,'#84dacc')
            sheet.paste(im.crop((0,top,1536,bot)).resize((width,height),Image.Resampling.LANCZOS),(x,y+34))
    sheet.save(ROOT/f'Results/{name}.png')
if __name__=='__main__':
    board('FieldProps',[[('Board','Distance marker at the edge of 07R'),('Wind','Daytime wind indicator near 07R')]],335,1210,710,
          'KDAB    /    Daytime ground references','Illustrative fixtures for optical testing. Locations and wind direction are synthetic.')
    board('FieldReview',[[('Storage','Storage rows west of the research park'),('Lab','Adjacent roof and service apron')],
         [('Crosswind','Crosswind strip looking northwest'),('Taxiway','Eastern taxiways looking west')]],309,1224,800,
         'KDAB    /    Ground and near-field detail','Offscreen Unreal Engine captures   •   Local Cesium 3D Tiles   •   Synthetic paint and building finishes')
    board('FieldComparison',[[('Runway_preField','Earlier foreground'),('Runway','Fitted roofs and facade detail')],
         [('Airfield_preField','Earlier terrain'),('Airfield','Additional pavement and crosswind markings')]],490,1070,835,
          'MicaPlex    /    Sightline and airfield comparison','Same camera, orientation, exposure and crop in each row. The upper row uses the rooftop inspection lens.')
