"""Run a short instrumented flyby over localhost without any live aviation messages."""
import time,math,json,socket,argparse
from scenario import *
def fly(t):
    poses=[]
    for ac in initial:
        x,y,z=enu(*ac['llh'])
        rate={'C172P':41,'DA42':46,'DA62':67,'A320neo':82,'B739':75}[ac['id']]
        h=ac['heading']
        yawrate=math.degrees(9.80665*math.tan(math.radians(ac['roll']))/rate)
        mid=math.radians(h+yawrate*t/2)
        travel=rate*t*np.sinc(yawrate*t/360)
        climb={'C172P':3.5,'DA42':4.8,'DA62':0,'A320neo':7,'B739':-3.9}[ac['id']]
        lon,lat,alt=llh([x+travel*math.sin(mid),y+travel*math.cos(mid),z+t*climb])
        poses.append(dict(id=ac['id'],kind='truth',t=t,lon=lon,lat=lat,h=alt,heading=(h+yawrate*t)%360,pitch=ac['pitch'],roll=ac['roll']))
    return poses
initial=snapshot()
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--hz',type=int,default=30,choices=range(1,121))
    parser.add_argument('--seconds',type=float,default=10)
    parser.add_argument('--start-delay',type=float,default=0)
    args=parser.parse_args()
    if not 0<args.seconds<=12:parser.error('short pass duration in (0,12]')
    time.sleep(args.start_delay)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        start=time.monotonic()
        k=0
        while k/args.hz<args.seconds:
            t=k/args.hz
            time.sleep(max(0,start+t-time.monotonic()))
            for msg in fly(t):
                sock.sendto(json.dumps(msg).encode(),('127.0.0.1',49008))
            k+=1
    print('Sent',k*len(initial),'pose datagrams in',round(time.monotonic()-start,3),'s')
