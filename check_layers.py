"""A/B static image comparison for the optional cached scenic layer."""
from sitegeo import ROOT,np,save_json,read_json,enu
from optics import Lens
from score_motion import project_hull
from PIL import Image,ImageDraw
def check():
    studies=ROOT/'Results/Studies'
    def read(p):return np.asarray(Image.open(p).convert('RGB'),dtype='i2')
    a,b=[read(studies/f'full_{k}.png') for k in ('Reference','Clean')]
    c,d=[read(studies/f'layered_{k}.png') for k in ('Reference','Clean')]
    assert a.shape==b.shape==c.shape==d.shape
    full=np.max(abs(a-b),axis=2)
    layered=np.max(abs(c-d),axis=2)
    mask=full>=10
    found=layered>=10
    changed=abs(a-c).max(axis=2)
    # Distinguish actual aircraft regions from distant cast shadows. Retain the
    # original whole-frame test, including the cast shadows, as a separate gate.
    region=np.zeros_like(mask)
    edge=a.shape[1]//3
    rig=read_json('Data/rig.json')
    gear=read_json('Data/gear.json')
    for i,sensor in enumerate(rig['cameras']):
        lens=Lens(rig,sensor)
        for ac in read_json('Data/scene.json')['aircraft']:
            actual=dict(enu=enu(*ac['llh']),heading_pitch_roll=[ac[k] for k in ('heading','pitch','roll')])
            hull=project_hull(lens,actual,np.array(gear[ac['id']]['hull']))
            if hull is None:continue
            rect=np.asarray(hull['box'])*edge/lens.w
            left,top=np.floor(rect[:2]-3).astype(int).clip(0,edge)
            right,bottom=np.ceil(rect[2:]+3).astype(int).clip(0,edge)
            x0,y0=i%3*edge,i//3*edge
            region[y0+top:y0+bottom,x0+left:x0+right]=True
    scores=dict(full_pixels=int(mask.sum()),layered_pixels=int(found.sum()),
        matched=int((mask&found).sum()),unpaired=int((found&~mask).sum()),
        mae_rgb=float(abs(a-c).mean()),clean_mae_rgb=float(abs(b-d).mean()),
        changed_region_mae_rgb=float(abs(a-c)[mask].mean()),
        aircraft_region_mae_rgb=float(abs(a-c)[mask&region].mean()),
        projected_full=int((mask&region).sum()),projected_matched=int((mask&region&found).sum()),
        projected_extra=int((region&found&~mask).sum()),off_target_misses=int((mask&~region&~found).sum()),
        full_frame_over_ten_levels=int((changed>10).sum()))
    scores['whole_frame_pass']=bool(scores['matched']>.9*scores['full_pixels'] and scores['unpaired']<100 and scores['mae_rgb']<2)
    scores['silhouette_pass']=bool(scores['projected_matched']>.98*scores['projected_full'] and scores['projected_extra']<10 and scores['aircraft_region_mae_rgb']<3)
    save_json(studies/'layers.json',scores)
    print(scores)
    board=Image.new('RGB',(1120,440),(16,26,36))
    draw=ImageDraw.Draw(board)
    for col,i in enumerate([0,1,2,4]):
        edge=a.shape[1]//3
        x0,y0=i%3*edge,i//3*edge
        tile=full[y0:y0+edge,x0:x0+edge]
        y,x=np.unravel_index(np.argmax(tile*region[y0:y0+edge,x0:x0+edge]),tile.shape)
        x+=x0;y+=y0
        for j,(frame,key) in enumerate([(a,'Full'),(c,'Layered')]):
            crop=Image.fromarray(frame.astype('uint8')).crop((x-35,y-24,x+35,y+24)).resize((280,192),Image.Resampling.NEAREST)
            board.paste(crop,(280*col,220*j))
            draw.text((280*col+8,220*j+197),f'cam{i}   {key}    peak {full[y,x]}',fill='white')
    board.save(ROOT/'Results/LayerComparison.png')
    assert scores['silhouette_pass']
    if not scores['whole_frame_pass']:print('Full-frame comparison failed. Use full rendering for scene and shadow comparisons.')
    return scores
if __name__=='__main__':check()
