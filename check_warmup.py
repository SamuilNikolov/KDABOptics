"""Compare fixed-pose cache captures and report transition and rendering cost."""
from profile_approach import out
from sitegeo import np,read_json,save_json
from study_images import image,lens_image
from PIL import Image,ImageDraw,ImageFont
import cv2

def check():
    board=Image.new('RGB',(1472,800),'#101b26')
    draw=ImageDraw.Draw(board)
    def label(x,y,text,pt=18,b=False):
        font='segoeuib' if b else 'segoeui'
        draw.text((x,y),text,fill='white' if b else '#d2dce4',font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',pt))
    label(20,14,'KDAB   /   Cached sky refresh',30,True)
    rows={}
    for j,name in enumerate(['snapshot','warmup']):
        folder=out/name
        data=read_json(folder/'profile.json')
        assert data['producer']['dropped']==0
        clear,cloud=data['stages']
        gap=cloud['raw'][0][2]-clear['raw'][-1][2]
        name_label='Original' if j==0 else 'Reduced capture count'
        x=20+j*724
        label(x,82,name_label,21,True)
        label(x,122,f'Clear to cloud sample gap   {gap:.2f} s     /     median cloud frame    {cloud["frame_ms"][0]:.1f} ms')
        a,c,b=[image(folder/(k+'.png'))[0] for k in ('clear1','cloud1','cloud40')]
        baseline=image(out/'snapshot/clear1.png')[0]
        dc=cv2.absdiff(a,baseline)
        changes=int((dc.max(2)>2).sum())
        row=rows[name]=dict(transition_gap_s=float(gap),settled_s=cloud.get('settled_s'),
            median_ms=cloud['frame_ms'][0],clear_error=float(dc.mean()),clear_over2=changes,
            cloud_difference=float(cv2.absdiff(c,a).mean()),cloud_drift=float(cv2.absdiff(c,b).mean()))
        print(name,row)
        for i,(src,lens,view) in enumerate([(a,0,'Clear    /    Cam 0'),(c,0,'Broken clouds    /    Cam 0'),(c,4,'Sky    /    Cam 4')]):
            m=lens_image(src,lens)
            crop=m[356:602,50:974] if lens==0 else m[410:656,50:974]
            board.paste(Image.fromarray(crop[:,:,::-1]).resize((704,187),Image.Resampling.LANCZOS),(x,173+i*211))
            label(x,149+i*211,view,16,True)
    board.save(out/'warmup/Refresh.png')
    save_json(out/'warmup/refresh.json',rows)
    r=rows['warmup']
    assert r['clear_error']<.2 and r['cloud_drift']<.05 and r['cloud_difference']>1.
    assert r['transition_gap_s']<rows['snapshot']['transition_gap_s']*.7
if __name__=='__main__':check()
