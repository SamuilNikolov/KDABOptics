"""Read one read-only sample from the isolated game started for the coverage test."""
from sitegeo import ROOT,save_json
from stream import Subscriber
import cv2,re
from runway_pair import ready
folder=ROOT/'Results/Coverage/direct'
text=(folder/'run.log').read_text(errors='replace')
assert 'Optics bounded lab ending' not in text
pid=int(re.search(r'Optics stream pid=(\d+)',text)[1])
with Subscriber(pid) as sub:
    f=sub.read(2)
    print(f.meta['frame'],f.meta['accepted'],f.meta['rejected'],ready(f.meta,True))
    print([(k,c['forward'],c['ev'],c['fov'],c['direct'])for k,c in f.meta['cameras'].items()])
    save_json(folder/'centres.json',f.meta)
    cv2.imencode('.png',cv2.resize(f.bgr,(1200,800),interpolation=cv2.INTER_AREA))[1].tofile(folder/'Pair.png')
