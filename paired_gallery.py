"""Per-pixel review of matched views after the inference and score stages."""
from fisheye_gallery import Plate,crop,Fleet,ink,teal,pale,gold,out,read_json,np
from tilted_run import folder_for
import sys

def draw(name,indices,tag):
    folder=folder_for(name)
    data=read_json(folder/'motion/support.json')['items']
    first=read_json(folder/'support.json')['items']
    setup=read_json(folder/'design.json')
    fleet=Fleet()
    board=Plate(1540,252+165*len(indices))
    board.head('Seeing aircraft at the pixel limit',
               f"{setup['fov']}° field and +{setup['pitch']}° elevation. The two views show the same instant. The crops use nearest-neighbor enlargement.")
    for x,title in zip([32,276,642,1010,1168,1320],['Target','First lens','Second lens','CNN','Guarded','At this instant']):
        board.word(x,134,title,19,ink,True)
    for i,idx in enumerate(indices):
        item=data[idx]
        y=178+i*165
        board.d.line((32,y-9,1500,y-9),fill='#34485c')
        plan=item['plan']
        board.word(32,y+8,plan['subject'],23,ink,True)
        board.word(32,y+46,plan['phase'].capitalize(),19,pale)
        board.word(32,y+85,f"{plan['start_s']+19/12:.2f} s",17,pale)
        detail=read_json(folder/'motion'/f'{idx:02d}.score.json')
        measurement=detail['nominal'][4]
        row=item['rows'][4]
        assert row['frame']==measurement['n']==19
        matches=set(map(tuple,detail['matching'][12]['pairs']))
        obs={q['camera']:q for q in measurement['per_lens'] if (q['camera'],q['track']) in matches}
        cams=row['spans_and_margins']
        chosen=sorted(map(int,cams),key=lambda k:(k not in obs,-cams[str(k)][1]))[:2]
        for j,k in enumerate(chosen):
            x=276+366*j
            picture,_,target=crop(fleet,folder,idx,k)
            cx,cy=np.rint(target['center']).astype(int)
            pix=picture.crop((cx-24,cy-8,cx+24,cy+8))
            board.photo(pix,x,y,336,112,True)
            if k in obs:
                tx,ty=(np.asarray(obs[k]['observed_px'])-[cx-24,cy-8]+.5)*7+[x,y]
                for a in (-1,1):
                    board.d.line((tx+a*13,ty,tx+a*22,ty),fill=gold,width=2)
                    board.d.line((tx,ty+a*13,tx,ty+a*22),fill=gold,width=2)
            board.word(x,y+120,f"Camera {k}    •    {target['size']:.1f} px projected",16)
        for x,j,c in [(1010,first[idx],pale),(1168,item,teal)]:
            n=j['counts'].get('confirmed',0)
            board.word(x,y+34,f'{n} / 15',23,c,True)
        board.word(1320,y+25,f"{row['supported_views']} matched",19,ink)
        board.word(1320,y+60,'with lock',17)
        board.word(1320,y+98,f"{row['whole']} full views",16,pale)
    bottom=board.im.height-65
    board.word(32,bottom,'Gold marks a locked image observation paired to the target hull. Each 48 × 16 px crop is centered on the reference hull for review only.',17)
    board.word(32,bottom+28,'Counts show moments with at least two supported views per clip. Two lenses share a viewpoint. Dim background changes can also appear in both.',17)
    board.save(tag)
if __name__=='__main__':
    draw('balanced',[1,8,16,17,21,28],'Guarded')
