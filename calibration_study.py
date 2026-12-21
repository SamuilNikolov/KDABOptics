"""Perturb only the interpretation of frozen paired observations at the fusion boundary.
The image tracker and scene remain fixed to isolate the effect of metadata error.
"""
from tilted_run import folder_for
from sitegeo import read_json,save_json,np,llh
from monitor import Monitor,PersistentGate
from flight import Fleet
from optics import lens_from_record,axes
from fisheye_gallery import Plate,teal,ink,pale,gold,out
import copy

cases={'nominal':[0.],'heading_deg':[.25,1.,2.],'focal_pct':[.5,2.,5.],'center_x_px':[2,8,16],
       'eye_up_m':[.5,2.,10.],'report_lag_s':[.05,.25,.5]}
folder=folder_for('balanced')/'motion'
def lenses(cal,kind,value):
    data=copy.deepcopy(cal)
    for q in data['cameras'].values():
        if kind=='eye_up_m':q['enu'][2]+=value
        if kind=='center_x_px':q['cx']+=value
        if kind=='heading_deg':
            a=np.deg2rad(value)
            for key in ('forward','right','up'):
                x,y,z=q[key]
                q[key]=[x*np.cos(a)+y*np.sin(a),y*np.cos(a)-x*np.sin(a),z]
        if kind=='focal_pct':
            assert not q['focal_override_px'] and not any(q['k'])
            q['focal_override_px']=data['edge']/np.radians(q['fov'])*(1+value/100)
    return [lens_from_record(data,i) for i in range(6)]

def clips():
    fleet=Fleet()
    for j in range(30):
        q=read_json(folder/f'{j:02d}.json')
        t=np.array([r['t'] for r in q['rows']])
        q['baseline']=read_json(folder/f'{j:02d}.score.json')
        q['reports']={}
        for lag in (0,*cases['report_lag_s']):
            states=fleet.at(t-lag)
            truth={k:llh(a[:,:3]) for k,a in states.items()}
            q['reports'][lag]=[{k:dict(t=v,lon=a[n,0],lat=a[n,1],h=a[n,2]) for k,a in truth.items()} for n,v in enumerate(t)]
        yield q

def simulate(source,kind,value,when):
    samples=[];times=[];alerts=[];angle=[];quality=0
    cal=source[0]['calibration']
    true=lenses(cal,'nominal',0)
    changed=lenses(cal,kind,value)
    for j,q in enumerate(source):
        assert q['calibration']==cal
        monitor=Monitor(q['reports'][0][0].keys())
        gate=PersistentGate()
        alarm=False
        errors=[]
        for n,frame in enumerate(q['rows']):
            if n<7:continue
            on=(n>=when)
            lag=value if on and kind=='report_lag_s' else 0
            state=monitor.step(frame['t'],changed if on else true,frame['objects'],q['reports'][lag][n])
            if n<15:continue
            record=state[q['plan']['subject']]
            active=gate.update(record)
            if kind=='nominal' or not on:
                assert dict(n=n,active=active,**record)==q['baseline']['nominal'][n-15]
            if n<18:continue
            alarm|=active
            if record['state']!='measured':continue
            pairs=set(map(tuple,q['baseline']['matching'][n-7]['pairs']))
            paired=sum((v['camera'],v['track']) in pairs for v in record['per_lens'])
            quality+=int(paired>=2)
            errors.append(record['angle_deg'])
        angle.extend(errors)
        samples.append(len(errors))
        if alarm:alerts.append(j)
    return dict(parameter=kind,value=value,from_index=when,available=sum(samples),supported=quality,
           angles=np.percentile(angle,[50,95]).tolist() if angle else None,alert_clips=alerts,per_clip=samples)
def run():
    data=list(clips())
    records=[]
    for key,values in cases.items():
        for v in values:
            test=[simulate(data,key,v,n) for n in (7,18)]
            records.append(test)
            print(key,v,*[(r['available'],len(r['alert_clips'])) for r in test],flush=True)
    save_json(out/'metadata_error.json',records)
    gallery(records)
def gallery(records):
    board=Plate(1550,363+58*len(records))
    board.head('When correct reports look inconsistent','Frozen 135° / +25° paired observations. Only the measurement geometry or report time changes. The camera images stay fixed.')
    headers=['Error assumed','From acquisition','After lock']
    for x,k in zip((36,408,971),headers):board.word(x,134,k,21,teal,True)
    for x in (408,971):
        for dx,h in zip((0,162,366),('Used / 360','Median / p95','Alerts / 30')):
            board.word(x+dx,172,h,17,ink,True)
    labels=dict(nominal='Unchanged',heading_deg='Yaw   +{}°',focal_pct='Focal length   +{}%',center_x_px='Center   +{} px right',eye_up_m='Height   +{} m',report_lag_s='Report lag   {} s')
    for j,record in enumerate(records):
        y=219+58*j
        if j%2==0:board.d.rectangle((22,y-11,1524,y+35),'#192e40')
        board.word(36,y,labels[record[0]['parameter']].format(record[0]['value']),19,ink)
        for x,q in zip((408,971),record):
            board.word(x,y,q['available'],19,ink)
            board.word(x+162,y,'{:.2f}° / {:.2f}°'.format(*q['angles']) if q['angles'] else 'Unavailable',18)
            n=len(q['alert_clips'])
            board.word(x+366,y,n,19,gold if n else pale,True)
    y=227+58*len(records)
    for j,text in enumerate([
         'Both columns score the final 12 frames of 30 clips. The first uses incorrect metadata from the start. The second changes it three frames after acquisition.',
         'Used counts two-view measurements. An acquisition failure can suppress an alert. Each alert requires three consecutive residuals over 1.5°.',
         'These are sensitivity checks for the comparison stage on one synthetic sequence. The live system normally resets its locks when calibration changes.']):
        board.word(35,y+34*j,text,17)
    board.save('MetadataError')
if __name__=='__main__':run()
