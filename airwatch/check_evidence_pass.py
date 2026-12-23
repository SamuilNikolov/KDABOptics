"""Check the archived A320neo comparison without the video or local ML dependencies."""
import json
import math
from statistics import median

from .check_archive import METRICS, read, rows, verify_files


def derive(position,height):
    if len(position)!=80 or len(height)!=39:
        raise ValueError('incomplete replay')
    by_time = {}
    for i,r in enumerate(position):
        t,d = float(r['stamp']),float(r['when'])
        if (t in by_time or abs(t-i/5)>.06 or not .24999<=d-t<=.26001
                or r['support'] not in ('none','unique','history_only')):
            raise ValueError('unexpected report schedule')
        by_time[t] = r
        delta = json.loads(r['injected_enu_m'])
        on = 20<=i<60
        if (math.dist(delta,[0.,25.,10.] if on else [0.,0.,0.])>1.e-5
                or not 0<=float(r['truth_m'])<=math.hypot(25,10)+1.e-6
                or bool(float(r['truth_m'])>1)!=on):
            raise ValueError('changed shift')
        if r['persistent'] not in ('','True','False') or bool(r['measured_m'])!=bool(r['persistent']):
            raise ValueError('invalid decision')
        if r['persistent']:
            if not 0<=float(r['lower_m'])<=float(r['measured_m']):
                raise ValueError('invalid lower bound')
            if r['persistent']=='True' and (float(r['lower_m'])<=0 or not r['optical']):
                raise ValueError('alarm without support')
    start,stop = (float(position[i]['stamp']) for i in (20,60))
    active = [float(r['when']) for r in position if r['persistent']=='True']
    alarm = active[0]
    clear = next(float(r['when']) for r in position if float(r['when'])>alarm and r['persistent']=='False')
    if active[-1]>=clear:
        raise ValueError('more than one episode')
    level = [r for t,r in by_time.items() if start+2.<=t<stop]
    steady = []
    for r in height:
        t,first = float(r['stamp']),float(r['first'])
        points = [v for s,v in by_time.items() if first<=s<=t]
        if (t not in by_time or first not in by_time or not 5.89<t-first<6.11
                or not 1.2499<=float(r['when'])-t<=1.36
                or len(points)!=int(r['samples']) or len(points)!=31
                or sum(p['support']=='history_only' for p in points)!=int(r['history'])
                or not float(r['low500'])<=float(r['low50'])<=float(r['estimate'])
                   <=float(r['high50'])<=float(r['high500'])):
            raise ValueError('inconsistent height decision')
        if first>=start and t<stop:
            steady.append(r)
    return dict(start_s=start,stop_s=stop,alert_s=alarm,lag_s=alarm-start,cleared_s=clear,
                all_packets=len(position),steady_packets=len(level),
                transverse_m=median(float(r['measured_m']) for r in level),
                expected_m=median(float(r['truth_m']) for r in level),
                median_abs_error_m=median(abs(float(r['truth_m'])-float(r['measured_m'])) for r in level),
                mean_fit_windows=len(steady),history_only=sum(r['history']==r['samples'] for r in steady),
                height_m=median(float(r['estimate']) for r in steady),
                span_m=median(float(r['span']) for r in steady),
                positive_50=sum(float(r['low50'])>0 for r in steady),
                positive_500=sum(float(r['low500'])>0 for r in steady))


def verify(root=METRICS):
    folder = root/'evidence_865'
    verify_files(folder)
    info = read(folder/'manifest.json')
    result = derive(rows(folder/'position.csv'),rows(folder/'height.csv'))
    if (info['summary']!=result or info['kind']!='synthetic' or info['split']!='development'
            or info['frames']!=480 or info['fps']!=30 or info['hold_ms']!=250):
        raise ValueError('unexpected replay summary')
    return result


if __name__=='__main__':
    print(verify())
