"""Fixed registered roof and door strips on camera 1 of the Cessna outbound view."""
from night_report import ROOT,read,export
import cv2,numpy as np
cv2.setNumThreads(1)
def compare(first,second):
    fields=[('roof_rear',364,402,350,6),('hangar_doors',452,420,361,26),
            ('lower_panels',520,461,278,69),('control_grass',32,387,183,36)]
    a,b=[read(folder/'trial.json') for folder in [first,second]]
    for trial in (a,b):
        assert trial['actor']=='C172P' and trial['edge']==1024
        c=trial['lenses']['cam1']
        assert c['fov']==35 and c['height']==576
        for k in ('enu','forward','right','up','f_px','cx','cy'):
            assert np.allclose(c[k],a['lenses']['cam1'][k])
    for shot in ['StartContext','EndContext']:
        for folder in (first,second):
            luma=cv2.imdecode(np.fromfile(folder/(shot+'.png'),np.uint8),0)[:576].astype('f')
            fine=luma-cv2.GaussianBlur(luma,(9,9),1.5)
            if folder==first:ref=luma
            for feature,x,y,w,h in fields:
                area=np.s_[y:y+h,x:x+w]
                delta=abs(luma[area]-ref[area])
                yield dict(run=folder.parent.name,frame=shot,area=feature,
                    mean=round(float(luma[area].mean()),2),fine_sd=round(float(fine[area].std()),3),
                    mean_difference=round(float(delta.mean()),3),over4_pct=round(float((delta>4).mean()*100),2))

if __name__=='__main__':
    import sys
    if '--test' in sys.argv:
        p=ROOT/'P4_pair768_3_2_1/03_C172P_outbound'
        print(list(compare(p,p))[:4])
    else:
        rows=[]
        for stamp in [2050,1450]:
            folders=[ROOT/f'Z5_park{i}_{stamp}'/'00_C172P_outbound' for i in [0,1]]
            if all(read(p.parent/'state.json',{}).get('stage')=='complete' for p in folders):
                rows.extend(compare(*folders))
        if rows:
            export('patina.csv',rows)
            for row in rows:
                if row['frame'].startswith('Start') and 'park1_' in row['run']:print(*row.values())
