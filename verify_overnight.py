"""Packet ordering and camera gate checks. Does not open UE, sockets or the viewer."""
import weather_studio as weather,bridge
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import math
from itertools import product
def check():
    n=0
    bridge.limits['fov']=(4,240)
    for projection,aspect,fit in product(weather.projections,weather.ratios,weather.fits):
        if fit=='circle' and projection=='rectilinear':
            try:weather.set_viewer_format(projection,aspect,fit)
            except ValueError:continue
            raise AssertionError('rectilinear circle')
        weather.set_viewer_format(projection,aspect,fit)
        for target in (None,(8,24)):
            weather.subject_fields=target
            messages=[]
            def push(k,c,row):messages.append(bridge.validate(k,c,row))
            with patch.object(bridge.hub,'push',push):weather.submit(weather.config(field=107))
            assert len(messages)==15
            for i in range(6):
                p=messages[3+i];f=messages[9+i]
                assert p['t']<f['t'] and p['id']==f['id']
                assert p['fov']==f['fov']==(target[i] if target and i<2 else 107)
                assert f['projection']==weather.projections.index(projection) and f['fit']==weather.fits.index(fit)
                assert abs(f['aspect']-weather.ratios[aspect])<1.e-9
            n+=1
    for width in (512,768,1024,1280,1536):
        ctx=SimpleNamespace(bgr=np.zeros((2*width,3*width,3),'uint8'),meta={'cameras':{}})
        for i in range(6):
            y,x=divmod(i,3)
            h=2*round(width/list(weather.ratios.values())[x]/2)
            ctx.meta['cameras'][f'cam{i}']=dict(height=h)
            start=y*width+(width-h)//2
            ctx.bgr[start:start+h,x*width:(x+1)*width]=i+1
            gate=weather.image_gate(ctx,i+1)
            assert gate.shape==(h,width,3) and np.all(gate==i+1)
        assert weather.image_gate(ctx,0) is ctx.bgr
    print(n,'valid format configurations and 30 exact active rectangles passed')
if __name__=='__main__':check()
