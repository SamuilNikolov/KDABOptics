"""Validate viewer settings, no sockets, engine, display or file output."""
from types import SimpleNamespace
import math,json
import weather_studio as w
import studio_profile as p
from runway_views import departures
from sitegeo import ROOT

def check():
    assert set(p.weather)==set(w.presets)
    values={}
    for k in w.presets:values[k]=w.config(preset=k,hour=20.5)
    assert values['scattered'][0][2]['sky_factor']==1.4
    w.use_realistic=True
    count=0
    try:
        assert p.sunlight_lift('scattered',9.78)==1
        assert all(p.sunlight_lift('scattered',x)==0 for x in (-15,0,22,80))
        assert p.sunlight_lift('storm',9.78)==0
        for preset,expected in [('scattered',.0018),('clear',.00075)]:
            assert w.config(preset=preset,hour=20.5)[0][2]['fog_density']==expected
            for value in [0.,.0036]:
                assert w.config(preset=preset,hour=20.5,fog_density=value)[0][2]['fog_density']==value
        assert w.config(hour=23.55)[0][2]['sky_factor']==2.7
        assert w.config(hour=23.55,sky_factor=1.4)[0][2]['sky_factor']==1.4
        # Keep saved visual controls aligned with explicit live controls.
        manual=w.config(preset='overcast',hour=15,sky_factor=1.82,fog_density=.025,ev=13.2)
        assert manual[0][2]['sky_factor']==1.82 and manual[0][2]['fog_density']==.025
        assert all(q[2]['ev']==13.2 for q in manual[3:9])
        for projection in w.projections:
            for sensor in w.ratios:
                for fit in w.fits:
                    if projection=='rectilinear' and fit=='circle':continue
                    w.set_viewer_format(projection,sensor,fit)
                    for k in w.presets:
                        width=108 if projection=='rectilinear' else 190
                        t=w.config(preset=k,hour=20.5,field=width)
                        assert len(t)==15
                        assert math.isclose(t[3][2]['ev'],values[k][3][2]['ev']-p.compensation(k))
                        assert all(v['fov']==width for _,_,v in t[3:])
                        for opt,v in p.weather[k].items():
                            assert any(row.get(opt)==v for _,_,row in t[:3])
                        count+=1
        w.bridge.limits['fov']=(4,240)
        w.set_viewer_format('rectilinear','16:9','width')
        for subject,(_,f) in departures.items():
            w.subject_fields=(f,24.)
            assert w.config()[3][2]['fov']==f
            t=w.config(primary_field=6.,context_field=20.,sky_factor=1.71,ev=13.88,field=72)
            assert t[0][2]['sky_factor']==1.71
            assert [i[2]['fov'] for i in t[3:]]==[6,20,72,72,72,72]*2
            assert all(i[2]['ev']==13.88 for i in t[3:9])
            for bad in (3.99,155.01,float('nan')):
                try:w.config(primary_field=bad)
                except ValueError:pass
                else:raise AssertionError('invalid field accepted')
        v=SimpleNamespace(mode='view',hybrid=True,refined=True,subject='B739',active=2,grid=2,projection='rectilinear',cube=1024,horizon=False)
        assert '-OpticsRidge=1' in p.renderer(v) and '-OpticsSteadySite' in p.renderer(v)
        assert '-OpticsInset=1.35' in p.renderer(v)
        assert '-OpticsTerminal' in p.renderer(v)
        assert {'-OpticsCables','-OpticsPatina'}<=set(p.renderer(v))
        v.cube=2048
        assert not {'-OpticsCables','-OpticsPatina'}.intersection(p.renderer(v))
        v.cube=1024
        assert {'-OpticsSolar','-OpticsIntegratedSun'}<=set(p.renderer(v))
        assert '-OpticsFleetAA' in p.renderer(v) and '-OpticsDrift' in p.renderer(v)
        assert '-OpticsFanFinish' in p.renderer(v)
        v.active=6;v.subject=None;v.projection='equisolid'
        assert '-OpticsFleetAA' not in p.renderer(v) and '-OpticsDrift' in p.renderer(v)
        assert '-OpticsFanFinish' in p.renderer(v)
        base=ROOT/'Sim/Content/KDABTiles'
        assert '-OpticsRidge=1' not in p.renderer(v) and '-OpticsSteadySite' not in p.renderer(v)
        assert '-OpticsInset=1.35' not in p.renderer(v)
        assert '-OpticsTerminal' not in p.renderer(v)
        assert '-OpticsPatina' not in p.renderer(v)
        assert not {'-OpticsSolar','-OpticsIntegratedSun'}.intersection(p.renderer(v))
        assert '-OpticsPark' in p.renderer(v) and '-OpticsSupports' not in p.renderer(v)
        assert '-OpticsCables' in p.renderer(v) and '-OpticsShoulder=.5' in p.renderer(v)
        assert '-OpticsAisle=1' in p.renderer(v)
        assert not any(opt.startswith(('-OpticsDiskEV','-OpticsVeil')) for opt in p.renderer(v))
        v.sun_stops=6.;v.scatter_percent=1.2
        assert {'-OpticsDiskEV=6','-OpticsVeil=0.012'}<=set(p.renderer(v))
        v.cube=2048
        assert not {'-OpticsCables','-OpticsAisle=1'}.intersection(p.renderer(v))
        for detail,prefix in [('Terminal',''),('PatinaTerminal','Cable'),('','Cable'),('Aisle1','Cable')]:
            nodes=json.loads((base/f'{detail}ParkConeMownWoodlineBoughShed{prefix}RoofLab.json').read_text())['root']['children']
            assert all((base/node['content']['uri']).is_file() for node in nodes)
        print(count,'weather and lens combinations,',len(departures),'subjects,',len(nodes),'hybrid layers')
    finally:
        w.use_realistic=False;w.viewer_format=None;w.subject_fields=None
        w.bridge.limits['fov']=(30,240)

def compare_deck(index):
    folder=ROOT/'Results/Overnight'/f'X7_deck{index}'
    previous=w.use_realistic
    w.use_realistic=True
    try:
        live=w.config(preset='overcast',hour=15)
        trials=list(folder.glob('*/trial.json'))
        assert len(trials)==2
        for source in trials:
            recorded=json.loads(source.read_text(encoding='utf-8'))
            for group,reference in zip(live[:3],(recorded['weather'],recorded['weather']['clouds'],recorded['precipitation'])):
                for key,value in group[2].items():
                    assert math.isclose(value,reference[key],rel_tol=1e-6,abs_tol=1e-7),key
            for i in range(2):
                assert math.isclose(live[3+i][2]['ev'],recorded['lenses'][f'cam{i}']['ev'],abs_tol=1e-5)
        print('Matched the saved X7 overcast settings for two aircraft and two cameras')
    finally:w.use_realistic=previous

def panel_precision():
    """An unrelated slider must not round the initial haze or freeze other defaults."""
    from unittest.mock import patch
    a=SimpleNamespace(preset='scattered',fog_density=.00075,hour=20.5,field=135)
    panel=w.Panel.__new__(w.Panel)
    values={}
    def update(label,window,value):values[label]=value
    with patch.object(w.cv2,'setTrackbarPos',side_effect=update), \
         patch.object(w.cv2,'getTrackbarPos',side_effect=lambda label,window:values[label]), \
         patch.object(w,'submit') as upload:
        panel.sync(a)
        values['Cloud %']=47
        panel.due=1
        panel.poll(a)
        assert a.coverage==.47 and a.fog_density==.00075 and not hasattr(a,'sky_factor')
        values['Fog x10000']=18
        panel.due=1
        panel.poll(a)
        assert a.fog_density==.0018 and upload.call_count==2
        print('Independent haze and cloud changes verified without display or sockets')

if __name__=='__main__':
    import sys
    panel_precision()
    check()
    if len(sys.argv)>1:compare_deck(int(sys.argv[1]))
