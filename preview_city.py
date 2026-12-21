"""Read one credited image from a live, owned UE camera feed for visual review."""
from stream import Subscriber
from pathlib import Path
import re
from runway_views import snap,credited,attribution,ROOT
log=ROOT/'Results/WeatherStudio/hybrid.log'
pid=int(re.search(r'Optics stream pid=(\d+)',log.read_text(errors='replace'))[1])
with Subscriber(pid) as s:
    f=s.read(8)
    w=f.meta
    assert 'google_meshes' in w
    print(w['google_meshes'],w['google_progress'],attribution(w)[:180])
    snap(ROOT/'Results/Hybrid/Loading.png',credited(f.bgr,w))
