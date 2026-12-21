"""Pixel evidence and geometric coverage at matched phase points.
For review only. The tracker has already run without target positions.
"""
from profile_run import designs,out,profiles
from visibility_audit import read_json,save_json,image,lens_image,lens_from_record,np,posed_hull,animation,Fleet,project_hull,zlib
from fisheye_gallery import Plate,ink,pale,teal,gold
from PIL import Image
import sys

def sky(lenses):
    # Equal solid angle samples covering the upper hemisphere.
    counts=np.zeros(7,int)
    for step in range(10):
        z,az=np.mgrid[step*100:step*100+100,0:1440]
        z=(z+.5)/1000
        az=(az+.5)*np.pi/720
        b=np.sqrt(1-z*z)
        dirs=np.stack((b*np.sin(az),b*np.cos(az),z),axis=2)
        dots=dirs@np.stack([l.R[0] for l in lenses]).T
        n=(dots>=np.cos([l.theta for l in lenses])).sum(2)
        counts+=np.bincount(n.ravel(),minlength=7)
    return (np.cumsum(counts[::-1])[::-1][1:]/counts.sum()).tolist()

def pixels(folder):
    assert (folder/'metrics.json').exists()
    cal=read_json(folder/'00.json')['calibration']
    lenses=[lens_from_record(cal,i) for i in range(6)]
    oracle=[q for q in read_json(out/'terrain_audit.json')['records'] if q['set']=='transfer' and q['n']==19]
    selected=[]
    fleet=Fleet()
    for j in range(30):
        item=read_json(folder/f'{j:02d}.json')
        assert item['calibration']==cal
        key=item['plan']['subject']
        t=item['rows'][19]['t']
        spec=fleet.info[key]
        pose=animation(key,spec,t+spec['offset'])
        hull=posed_hull(key,pose['gear'],pose['shaft_deg'])
        state=fleet.at(t)[key]
        assert oracle[j]['clip']==j and t==oracle[j]['t']
        for i,lens in enumerate(lenses):
            h=project_hull(lens,dict(enu=state[:3],heading_pitch_roll=state[3:]),hull)
            if not h or h['partial']:continue
            # Bounding rectangle padded by one pixel on all sides.
            x0,y0=np.maximum(0,np.floor(h['box'][:2]).astype(int)-1)
            x1,y1=np.minimum(1024,np.ceil(h['box'][2:]).astype(int)+2)
            axis=state[:3]-lens.eye
            offset=np.degrees(np.arccos(np.dot(axis,lens.R[0])/np.linalg.norm(axis)))
            selected.append(dict(clip=j,camera=i,view=h,offset=float(offset),pixels=[],area=[int(v) for v in [x0,y0,x1,y1]]))
    for j in range(30):
        raw=image(folder/f'{j:02d}.png')[0]
        assert zlib.crc32(raw)==read_json(folder/f'{j:02d}.json')['rows'][19]['crc']
        for q in selected:
            x0,y0,x1,y1=q['area']
            q['pixels'].append(lens_image(raw,q['camera'])[y0:y1,x0:x1].copy())
    for q in selected:
        stack=q.pop('pixels')
        current=stack.pop(q['clip'])
        ref=np.median(stack,axis=0)
        delta=np.abs(current-ref).max(2)
        q.update(over3=int(np.count_nonzero(delta>=3)),over10=int(np.count_nonzero(delta>=10)),peak=int(delta.max()))
    results=[]
    for j,ref in enumerate(oracle):
        signals=[s for s in selected if s['clip']==j]
        results.append(dict(clip=j,open_fraction=ref['open']/ref['vertices'],lenses=signals,
            paired_signal=sum(x['over10']>=3 for x in signals)>=2))
    report=dict(sky=sky(lenses),entries=results,paired_signal=sum(q['paired_signal'] for q in results))
    save_json(folder/'pixel_stats.json',report)
    print(folder.name,report['sky'][1],report['paired_signal'])

def sheets():
    board=Plate(1620,1540)
    board.head('Do the extra pixels show the aircraft?','Each crop covers 56 × 24 source pixels at the same instant and camera orientation. All four projections use a 160° field.')
    for j,key in enumerate(profiles):
        board.word(250+340*j,138,key.capitalize(),21,teal,True)
    cases=[(25,1),(13,5),(7,0),(2,0),(3,0),(23,1)]
    for r,(idx,cam) in enumerate(cases):
        y=184+r*210
        plan=read_json(out/'equidistant'/f'{idx:02d}.json')['plan']
        board.word(34,y+6,plan['subject'],23,ink,True)
        board.word(34,y+48,plan['phase'].capitalize(),19,pale)
        board.word(34,y+84,f'Camera {cam}',17)
        for j,key in enumerate(profiles):
            x=250+340*j
            stats=read_json(out/key/'pixel_stats.json')['entries'][idx]
            lens=next(s for s in stats['lenses'] if s['camera']==cam)
            if not j:board.word(34,y+118,f"{lens['offset']:.1f}° off axis",17)
            xy=np.rint(lens['view']['center']).astype(int)
            im=Image.fromarray(lens_image(image(out/key/f'{idx:02d}.png')[0],cam)[:,:,::-1])
            u,v=xy
            board.photo(im.crop((u-28,v-12,u+28,v+12)),x,y,315,135,True)
            board.word(x,y+148,f"{lens['view']['size']:.1f} px projected",17,ink,True)
            board.word(x+314,y+148,f"{lens['over10']} changed",17,gold,False,'rt')
    board.word(34,1446,'Changed pixels differ by at least 10 channel levels from the median of the 29 other snapshots in a one-pixel-padded hull rectangle.',17)
    board.word(34,1480,'The count is a contrast proxy. Clutter may also change. Projected size uses the larger hull dimension. Crops are centered after image tracking.',17)
    board.im.save(out/'AircraftPixels.png')
if __name__=='__main__':
    for key in sys.argv[1:]:
        assert key in designs
        pixels(out/key)
    if not sys.argv[1:]:sheets()
