"""Review the optional livery with uncensored UE crops from each side."""
from sitegeo import ROOT,read_json,save_json,np
from fisheye_gallery import Plate,teal,ink,Image
import hashlib
folder=ROOT/'Results/JetReview'
def crop(name,x,y,w,h):
    img=Image.open(folder/(name+'.png'))
    assert img.size==(1536,1536)
    return img.crop((x,y,x+w,y+h))
def run():
    variant=read_json(folder/'import.json')
    src=ROOT/'SourceAssets/Airline'
    body=read_json(src/'body.json')
    assert variant['body']['source']==body['sha256']==hashlib.sha256((src/'B739Lab.obj').read_bytes()).hexdigest()
    assert variant['artwork']['sha256']==hashlib.sha256((src/'JetResearch.png').read_bytes()).hexdigest()
    assert variant['body']['bounds_error_cm']<.04 and len(body['panes'])==6
    assert sum(body['materials'].values())==body['original_faces']+10+sum(map(len,body['panes']))
    log=(folder.parent/'jetcapture.log').read_text(errors='replace')
    assert 'Result={Success}' in log and 'Optics B739 airline paint active' in log and log.count('SENSOR_FRAME')==14
    p=Plate(1800,1375)
    p.head('Passenger aircraft at KDAB','Offscreen Unreal 5.6 renders at EV 14. Both sides use the same scale within each row. Illustrative markings for simulation only.')
    for row,(key,label) in enumerate([('B739','737-900ER    /    Optional research finish'),('A320neo','A320neo    /    Demonstrator')]):
        y=124+375*row
        p.word(32,y,label,21,teal,True)
        for col,side in enumerate(['Left','Right']):
            p.photo(crop(key+side,128,534,1280,472),32+874*col,y+36,864,319)
    for i,(tag,label,x,y) in enumerate([('Cockpit','Windshield and cabin glazing',6,523),('Engine','Inlet lip, fan and nacelle',160,375),('Tail','Fin, rudder and tailplane',360,251)]):
        p.word(32+583*i,883,label,20,ink,True)
        p.photo(crop('B739'+tag,x,y,1056,788),32+583*i,920,570,425)
    p.im.save(folder/'Jets.png')
    if (folder/'lab.json').exists():
        job=read_json(folder/'lab.json')
        assert job['settings']['airline'] and not job['error'] and job['status']=='ended'
        assert 'Optics B739 airline paint active' in (folder/'lab.log').read_text(errors='replace')
        print(job['summary'])
    print('Verified',variant['revision'],body['materials'])
if __name__=='__main__':run()
