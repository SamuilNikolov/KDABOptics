"""Prepare or review close-up renders of five physically scaled circuit actors."""
from flight import *
from airframe_pose import animation
from PIL import Image,ImageDraw
import cv2
out=ROOT/'Results/Stance'
out.mkdir(exist_ok=True)
def write():
    f=Fleet()
    jobs=[]
    for k,a in f.tracks.items():
        ev=f.info[k]['events']
        for phase,t in [('taxi',ev['exit']+45),('rotation',ev['liftoff']-.15),('climb',ev['liftoff']+6),
                         ('turn',ev['crosswind']+12),('touchdown',ev['touchdown']+.1)]:
            pose=sample(a,t).tolist()
            jobs.append(dict(key=k,phase=phase,pose=pose,**animation(k,f.info[k],t)))
    save_json('Data/stances.json',jobs)
def develop():
    jobs=read_json('Data/stances.json')
    for section,ids in [('GA',range(15)),('Jets',range(15,25))]:
        w,h=510,255
        board=Image.new('RGB',(3*w,((len(ids)+2)//3)*(h+26)),(11,18,25))
        draw=ImageDraw.Draw(board)
        for j,idx in enumerate(ids):
            job=jobs[idx];name=job['key']+'_'+job['phase']
            p=out/(name+'.hdr')
            raw=cv2.imdecode(np.fromfile(p,np.uint8),cv2.IMREAD_UNCHANGED)[:,:,:3]
            x=np.maximum(raw,0)/16384.
            y=np.clip(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14),0,1)
            srgb=np.where(y<=.0031308,12.92*y,1.055*y**(1/2.4)-.055)
            im=Image.fromarray(np.rint(srgb[:,:,::-1]*255).astype('uint8'))
            im.save(p.with_suffix('.png'))
            corner=(j%3*w,j//3*(h+26))
            board.paste(im.resize((w,h),Image.Resampling.LANCZOS),corner)
            draw.text((corner[0]+9,corner[1]+h+6),f"{name}    pitch {job['pose'][4]:+.1f}   bank {job['pose'][5]:+.1f}",fill='white')
        board.save(ROOT/f'Results/Stance{section}.png')
if __name__=='__main__':
    if '--review' in sys.argv:develop()
    else:write()
