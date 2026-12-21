"""Compare offscreen renders from the base and alternate local sites."""
from fisheye_gallery import Plate,ink,pale,teal,gold,Image,np
from sitegeo import ROOT,read_json,save_json
from pathlib import Path
import hashlib

out=ROOT/'Results/Scenery'
base=out.parent/'Capture'
new=out/'Views'
matching='WestRoof Runway Tower Apron Complex Sightline Airfield Crosswind Taxiway NorthLot'.split()
extra='Stadium Deck Far TowerRear Gates Pier Concourse GateView GateEngine NorthTaxi RampHigh RampDetail Diamonds RampRoof Grove'.split()
def read(tag,source=new):
    with Image.open(source/(tag+'.png')) as im:
        assert im.size==(1536,1536)
        return im.convert('RGB')

def audit():
    report={}
    for tag in matching+extra:
        current=np.asarray(read(tag))
        gray=current.mean(2)
        entry=dict(std=float(gray.std()),median=float(np.median(gray)),
                   black=float(np.mean(gray<1)),white=float(np.mean(gray>=254)),sha256=hashlib.sha256(current).hexdigest())
        assert entry['black']<.65 and entry['white']<.65 and entry['std']>5,(tag,entry)
        if tag in matching:
            delta=np.abs(current.astype('i2')-np.asarray(read(tag,base)))
            entry.update(changed_pct=float((delta.max(2)>12).mean()*100),mean_abs=float(delta.mean()))
        report[tag]=entry
        print(tag,round(entry['median']),round(entry['std']),round(entry.get('changed_pct',0),3))
    assert len(set(v['sha256'] for v in report.values()))==len(report)
    save_json(out/'visual_check.json',report)

def strip(im,y=.5,h=.5625):
    mid=int(im.height*y)
    half=round(im.height*h/2)
    assert mid>=half and mid+half<=im.height
    return im.crop((0,mid-half,im.width,mid+half))

def proof():
    # All views with identical grading. Full gate preserved in this overview.
    plate=Plate(1752,1988)
    plate.head('Airport survey','Full camera gates from the local Cesium tileset. Unreal offscreen capture at EV 14.')
    for j,tag in enumerate(matching+extra):
        x=26+342*(j%5);y=127+371*(j//5)
        plate.photo(read(tag),x,y,328,328)
        plate.word(x,y+336,tag,18,teal,True)
    plate.im.save(out/'Proof.png')

def compare():
    p=Plate(1600,1640)
    p.head('KDAB   /   Changes to the airfield','Same camera positions, field angles and exposure. The detailed version uses a separate local Cesium tileset.')
    p.word(30,137,'Original site',24,pale,True)
    p.word(810,137,'Enhanced site with parked aircraft',24,teal,True)
    for j,(name,legend,y) in enumerate([
            ('Apron','Terminal, atrium and parking stands',.50),
            ('Tower','Control tower and adjacent facilities',.48),
            ('WestRoof','View west from the roof of the MicaPlex',.49)]):
        top=185+j*479
        for col,src in enumerate([base,new]):
            p.photo(strip(read(name,src),y),30+780*col,top,760,428)
        p.word(33,top+438,legend,18,ink,True)
    p.im.save(out/'Change.png')

def details():
    p=Plate(1600,1660)
    p.head('Airport surroundings','Airside views in the alternate scene. Roof forms, apron assignments and vegetation are reconstructions.')
    for j,(name,legend,y) in enumerate([
            ('Pier','Terminal and apron',.5), ('GateView','Gate area',.5),
            ('NorthTaxi','Training apron',.5), ('Diamonds','Twin-engine trainers',.5),
            ('Stadium','Speedway grandstand',.5),('RampRoof','Training apron from the roof',.5)]):
        x=30+(j%2)*780
        top=133+(j//2)*497
        p.photo(strip(read(name),y),x,top,760,428)
        p.word(x,top+442,legend,20,ink,True)
    p.im.save(out/'Airside.png')
if __name__=='__main__':
    audit()
    proof()
    compare()
    details()
