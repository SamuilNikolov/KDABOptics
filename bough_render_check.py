"""Compare fixed sightlines at three vegetation distances. No semantic labels inferred."""
import cv2,numpy as np
from night_report import ROOT,export,read
from wet_registration import load
cv2.setNumThreads(1)
def run(group='Q_crown'):
    rows=[]
    for hour in (1500,2050):
        for shot,cam,name,l,t,r,b in [
                ('00_B739_rotate',1,'park',53,424,505,615),
                ('00_B739_rotate',1,'near',713,607,930,718),
                ('00_B739_rotate',0,'near',65,550,224,698),
                ('01_DA42_rotate',0,'belt',47,174,953,287),
                ('02_A320neo_land',0,'near_left',237,642,485,715),
                ('02_A320neo_land',0,'near_right',840,616,1042,718)]:
            for k in (0,1):
                p=ROOT/f'{group}{k}_{hour}'/shot
                d=read(p/'trial.json')
                if not d:break
                lm=d['lenses'][f'cam{cam}']
                assert lm['height']==720 and lm['fov']==(20 if cam else 6)
                im=load(p,cam,720)[t:b,l:r].astype('f')
                if k==0:ref=im;view=lm
                assert np.allclose(view['forward'],lm['forward']) and np.allclose(view['enu'],lm['enu'])
                mid=cv2.GaussianBlur(im,(0,0),1.25)
                wide=cv2.GaussianBlur(im,(0,0),7.0)
                diff=abs(im-ref)
                rows.append(dict(tag=p.parent.name,shot=shot,camera=cam,zone=name,
                    mean_luma=round(float(im.mean()),2),fine=round(float((im-mid).std()),2),
                    medium=round(float((mid-wide).std()),2),broad=round(float(wide.std()),2),
                    change_over_10_pct=round(100*float((diff>10).mean()),2),
                    fps=round(d['stats']['delivery_fps'],2)))
                print(*rows[-1].values())
    export('tree_regions.csv' if group=='Q_crown' else 'terminal_regions.csv',rows)
if __name__=='__main__':
    run()
    run('Q3_sprout')
