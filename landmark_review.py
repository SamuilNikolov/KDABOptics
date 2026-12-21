"""Side-by-side cuts of fixed inspection lenses. No synthesis or recoloring."""
from landmark_scan import folder,ROOT,np
from PIL import Image,ImageDraw,ImageFont
def build():
    for a,b,title in [('Tower','Complex','South airfield'),('Apron','Sightline','Apron and rooftop view')]:
        sheet=Image.new('RGB',(1600,1004),'#101c28')
        draw=ImageDraw.Draw(sheet)
        def caption(x,y,words,size=18,ink='white'):
            draw.text((x,y),words,font=ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf',size),fill=ink)
        caption(23,18,'KDAB   /   '+title,28)
        for col,name in enumerate(['Earlier reconstruction','Revised reconstruction']):
            caption(24+col*782,67,name,18,'#b6c8d6' if not col else '#75e8cb')
        for row,key in enumerate((a,b)):
            paths=[folder/(key+'-prior.png'),ROOT/f'Results/Capture/{key}.png']
            scale=1536
            height=864
            for col,path in enumerate(paths):
                im=Image.open(path).convert('RGB')
                assert im.size==(scale,scale)
                top=336 if key!='Sightline' else 220
                rect=im.crop((0,top,1536,top+height))
                sheet.paste(rect.resize((770,433),Image.Resampling.LANCZOS),(24+col*782,102+row*445))
        sheet.save(folder/(a+'Review.png'))
if __name__=='__main__':build()
