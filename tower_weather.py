"""Independent tower weather profiles and sensor colour response."""
from copy import deepcopy
from datetime import date
import json
import math
from pathlib import Path

import cv2
import numpy as np

import bridge
import weather_studio as studio


def deck(base,depth,coverage,density,scale,billow):
    return dict(base_m=base,thickness_m=depth,coverage=coverage,
                density=density,scale_m=scale,billow=billow)


def recipe(name):
    if name not in SKIES:
        raise ValueError('unknown sky')
    return deepcopy(SKIES[name])


def _sky(layers,minute=1140,day='2026-06-21',preset='scattered',kelvin=5900,
         transmission=.9,ev_bias=0.,fog=.0028,red_gain=1.,blue_gain=1.):
    precip = dict(zip(studio.keys[5:9],studio.presets[preset][5:9],strict=True))
    return dict(day=day,minute=minute,preset=preset,sun_kelvin=kelvin,**precip,
                transmission=transmission,ev_bias=ev_bias,fog_density=fog,
                red_gain=red_gain,blue_gain=blue_gain,layers=layers)


LOW = deck(720,1250,.57,1.,1700,.85)
MID = deck(2900,1300,.42,.6,3300,.5)
HIGH = deck(6600,920,.33,.32,6800,.12)
SKIES = {
    'high-noon':_sky([deck(1300,1400,0,1,1600,.7)],1050,preset='clear',
                     transmission=1,kelvin=5700,fog=.0009),
    'low-only':_sky([LOW]),
    'two-decks':_sky([LOW,HIGH]),
    'three-decks':_sky([LOW,MID,HIGH]),
    'sea-breeze':_sky([dict(deck(840,970,.40,.95,1050,.94),wind_east_mps=-4,wind_north_mps=1),
                       dict(deck(2850,1150,.39,.61,2250,.61),wind_east_mps=6,wind_north_mps=4),
                       dict(deck(7400,460,.41,.22,3650,.14),wind_east_mps=21,wind_north_mps=6)],
                      1190,kelvin=5250,fog=.0014),
    'coastal':_sky([deck(930,740,.36,.92,920,.88),deck(2950,950,.40,.48,1750,.57),
                    deck(7350,420,.43,.17,3150,.14)],1165,kelvin=5400,fog=.0019),
    'backlight':_sky([deck(1000,1300,.16,.65,2300,.72)],1346,'2026-10-30',
                     'clear',4300,1.,-.3,.0015),
    'sunset':_sky([deck(900,1100,.49,.86,2100,.8),HIGH],1349,'2026-10-30',
                  'scattered',3800,.86,-1.15,.0035,1.06,.94),
    'cold-front':_sky([deck(510,920,.73,1.4,2400,.35),deck(1900,3200,.82,1.6,4900,.92)],
                      1150,preset='rain',kelvin=7600,transmission=.43,fog=.014),
}


def load(path):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    packets(data)
    return data


def packets(data):
    if not isinstance(data,dict) or set(data)!=set(SKIES['sunset']):
        raise ValueError('expected a complete sky profile')
    if not isinstance(data['day'],str) or date.fromisoformat(data['day']).isoformat()!=data['day']:
        raise ValueError('use YYYY-MM-DD')
    if type(data['minute']) is not int or not 0<=data['minute']<1440:
        raise ValueError('minute must be in 0..1439 UTC')
    ranges = dict(ev_bias=(-4,4),red_gain=(.65,1.35),blue_gain=(.65,1.35),
                  transmission=(0,1),fog_density=(0,.2),sun_kelvin=(1700,12000))
    for key,(lo,hi) in ranges.items():
        if type(data[key]) not in (int,float) or not lo<=data[key]<=hi:
            raise ValueError('invalid '+key)
    bridge.validate_decks(data['layers'])
    state = studio.config(day=data['day'],hour=data['minute']/60,preset=data['preset'],
                          **{k:data[k] for k in studio.keys[5:9]},
                          transmission=data['transmission'],fog_density=data['fog_density'],field=42.)
    state[0][2]['sun_kelvin'] = data['sun_kelvin']
    state[1] = ('clouds','site',dict(layers=deepcopy(data['layers'])))
    for kind,key,payload in state:
        if kind=='lens':
            payload['ev'] += data['ev_bias']
        bridge.validate(kind,key,dict(t=1.,**payload))
    return state


def response(data):
    """Sensor gain in linearized sRGB. None keeps the original image unchanged."""
    if not data or data['red_gain']==data['blue_gain']==1:
        return None
    c = np.arange(256)[:,None]/255
    linear = np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
    y = np.minimum(1,linear*[data['blue_gain'],1.,data['red_gain']])
    return np.rint(255*np.where(y<=.0031308,12.92*y,1.055*y**(1/2.4)-.055)).astype('uint8').reshape(256,1,3)


def apply_response(pixels,lut):
    return cv2.LUT(pixels,lut) if lut is not None else pixels


def acknowledged(data,meta,stamps):
    weather = meta.get('weather',{})
    clouds = weather.get('clouds',{})
    for row,t in zip((weather,clouds,meta.get('precipitation',{})),stamps,strict=True):
        if abs(row.get('t',-1.)-t)>.000004:
            return False
    actual = clouds.get('layers',[])
    if len(data['layers'])!=len(actual):
        return False
    if abs(weather.get('sun_kelvin',0)-data['sun_kelvin'])>.1:
        return False
    return all(sent.keys()==read.keys() and
               all(math.isclose(v,read[k],abs_tol=1e-5) for k,v in sent.items())
               for sent,read in zip(data['layers'],actual,strict=True))


# These controls affect the two tower lenses. Editing is isolated until Enter.
_LAYER = [('base_m','Base / m',150,10000,25),('thickness_m','Depth / m',100,7500,25),
          ('coverage','Coverage',0,1,.01),('density','Density',.01,3,.01),
          ('scale_m','Scale / m',200,16000,50),('billow','Billow',0,1,.01)]
_LIGHT = [('minute','UTC',0,1439,1),('sun_kelvin','Sun / K',1700,12000,50),
          ('transmission','Sunlight',0,1,.01),('fog_density','Haze',0,.2,.0005),
          ('ev_bias','EV offset',-4,4,.05),('red_gain','Red gain',.65,1.35,.01),
          ('blue_gain','Blue gain',.65,1.35,.01)]
_PRECIP = [('rain','Rain',0,1,.01),('snow','Snow',0,1,.01),
           ('east_mps','East / m/s',-30,30,.5),('north_mps','North / m/s',-30,30,.5)]
_WIND = [('wind_east_mps','Deck east',-60,60,.5),('wind_north_mps','Deck north',-60,60,.5)]


class Panel:
    """Small in-view control surface. No additional OS window or network service."""
    def __init__(self,data):
        self.data = deepcopy(data)
        self.precip = False
        self.focus = 0
        self.sliding = None
        self.message = ''
        self.index = next((i for i,k in enumerate(SKIES) if SKIES[k]==data),-1)

    def select(self,n):
        self.index = n%len(SKIES)
        self.data = recipe(list(SKIES)[self.index])
        self.focus = 0
        self.sliding = None
        self.message = ''

    def key(self,k):
        if k in map(ord,'123+=-'):
            self.sliding = None
        if ord('1')<=k<=ord('3'):
            self.focus = min(k-ord('1'),len(self.data['layers'])-1)
        elif k==ord('p'):
            self.select(self.index+1)
        elif k==ord('t'):
            self.precip = not self.precip
            self.sliding = None
        elif k==ord('u') and self.precip:
            for key,*_ in _WIND:
                self.data['layers'][self.focus].pop(key,None)
            self.sliding = None
        elif k in (ord('+'),ord('=')):
            layers = self.data['layers']
            last = layers[-1]
            base = last['base_m']+last['thickness_m']+200
            if len(layers)<3 and base<=10000:
                layers.append(deck(base,800,.45,.6,3100,.5))
                self.focus = len(layers)-1
                self.message = ''
            else:
                self.message = 'Three layers maximum.' if len(layers)>=3 else 'Lower a deck first.'
        elif k==ord('-') and len(self.data['layers'])>1:
            self.data['layers'].pop(self.focus)
            self.focus = max(0,self.focus-1)
            self.message = ''
        elif k==ord('s'):
            import time
            folder = Path(__file__).resolve().parent/'Results'/'TowerSkies'
            folder.mkdir(exist_ok=True,parents=True)
            file = folder/f'sky-{time.time_ns()}.json'
            packets(self.data)
            with file.open('x',encoding='utf8') as f:
                json.dump(self.data,f,indent=2)
            self.message = 'Saved in Results/TowerSkies'

    def rows(self):
        for j,spec in enumerate(_LAYER):
            yield 222+j*32,self.data['layers'][self.focus],spec
        for j,spec in enumerate(_PRECIP if self.precip else _LIGHT):
            yield 457+j*32,self.data,spec
        if self.precip:
            for j,spec in enumerate(_WIND):
                yield 585+j*32,self.data['layers'][self.focus],spec

    def mouse(self,event,x,y,flags):
        if event==cv2.EVENT_LBUTTONUP:
            self.sliding = None
            return
        if event==cv2.EVENT_LBUTTONDOWN:
            self.sliding = None
            if 410<=y<=436 and 46<=x<=441:
                self.key(ord('t'))
                return
            if 161<=y<=193 and 46<=x<436:
                self.key(ord('1')+(x-46)//130)
                return
            if 172<=x<=359:
                self.sliding = next((i for i,(cy,_,_) in enumerate(self.rows()) if abs(cy-y)<15),None)
        elif event!=cv2.EVENT_MOUSEMOVE or not flags&cv2.EVENT_FLAG_LBUTTON:
            return
        if self.sliding is None:
            return
        _,row,(key,_,lo,hi,step) = list(self.rows())[self.sliding]
        if key.startswith('wind_') and key not in row:
            row.update(wind_east_mps=self.data['east_mps'],wind_north_mps=self.data['north_mps'])
        value = lo+round((x-172)/187*(hi-lo)/step)*step
        layers = self.data['layers']
        if key in ('base_m','thickness_m'):
            ceiling = layers[self.focus+1]['base_m'] if self.focus+1<len(layers) else 17500
            if key=='base_m':
                if self.focus:
                    prev = layers[self.focus-1]
                    lo = max(lo,prev['base_m']+prev['thickness_m'])
                hi = min(hi,ceiling-row['thickness_m'])
            else:
                hi = min(hi,ceiling-row['base_m'])
        row[key] = round(min(hi,max(lo,value)),5)
        self.message = ''

    def draw(self,view):
        if view.shape[0]<760 or view.shape[1]<500:
            return
        ink,mint,fog,white = (32,24,16),(175,228,89),(181,164,146),(246,242,239)
        def label(x,y,s,color=white,size=.46):
            cv2.putText(view,s,(x,y),cv2.FONT_HERSHEY_SIMPLEX,size,color,1,cv2.LINE_AA)
        cv2.rectangle(view,(24,57),(467,748),ink,-1)
        title = list(SKIES)[self.index] if self.index>=0 and self.data==list(SKIES.values())[self.index] else 'custom'
        label(46,92,'SKY   /   '+title.upper(),mint,.62)
        label(46,122,'P   Next sky       + / -   Add or remove layer',fog)
        label(46,147,'Select a layer, then drag the controls',fog)
        for i,b in enumerate(self.data['layers']):
            x = 46+i*130
            cv2.rectangle(view,(x,161),(x+123,193),mint if i==self.focus else (61,52,43),-1)
            label(x+10,183,f"{i+1}    {b['base_m']:.0f} m",ink if i==self.focus else white)
        label(46,428,self.data['day'],mint)
        label(190,428,'T   Light and colour' if self.precip else 'T   Precipitation and wind',mint)
        if self.precip:
            linked = 'wind_east_mps' not in self.data['layers'][self.focus]
            label(46,657,'Deck follows surface wind' if linked else 'U   Restore surface wind for this deck',fog)
        for y,row,(key,name,lo,hi,step) in self.rows():
            v = row[key] if key in row else self.data[key.removeprefix('wind_')]
            label(46,y+5,name)
            cv2.line(view,(172,y),(359,y),(88,76,62),3)
            end = round(172+187*(v-lo)/(hi-lo))
            cv2.line(view,(172,y),(end,y),mint,3)
            cv2.circle(view,(end,y),5,white,-1,cv2.LINE_AA)
            value = f'{v//60:02d}:{v%60:02d}' if key=='minute' else f'{v:g}'
            label(371,y+5,value,white,.44)
        label(46,695,'Enter   Apply      C   Cancel      S   Save',mint,.51)
        label(46,725,self.message or 'Changes apply together after Enter.',fog)
