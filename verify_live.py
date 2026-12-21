"""Bounded game-mode smoke run. Only send after the engine explicitly binds the correct socket."""
from pathlib import Path
import subprocess,sys,time,re,argparse,json,socket,shutil
parser=argparse.ArgumentParser()
parser.add_argument('--edge',type=int,default=768,choices=range(256,2049))
parser.add_argument('--cube',type=int,default=768,choices=range(256,2049))
parser.add_argument('--layered',action='store_true')
args=parser.parse_args()
root=Path(__file__).resolve().parent
exe=Path('C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe')
log=root/'Results/play.log'
cmd=[str(exe),str(root/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash','-nop4','-stdout','-FullStdOutLogOutput','-ResX=1024','-ResY=576','-OpticsQA',f'-OpticsCube={args.cube}',f'-OpticsEdge={args.edge}']
if args.layered:
    if args.cube>1536:parser.error('layered cube limited to 1536 px')
    cmd.append('-OpticsLayered')
with log.open('wb') as f:
    p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
    started=time.monotonic()
    while p.poll() is None and time.monotonic()-started<90:
        events=log.read_bytes()
        if b'Optics listening 127.0.0.1:49008 for 12 tracks' in events and b'Ready for replay' in events:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                for update in [dict(kind='lens',id='cam5',t=1,fov=140,ev=15),
                               dict(kind='camera',id='cam4',t=1,forward=0,right=0,up=0,heading=200,pitch=2,roll=15)]:
                    s.sendto(json.dumps(update).encode(),('127.0.0.1',49008))
            subprocess.run([sys.executable,str(root/'live_demo.py'),'--seconds','4','--hz','30'],check=True)
            break
        time.sleep(.08)
    p.wait(timeout=90)
msg=log.read_text(errors='replace')
m=re.search(r'Optics accepted=(\d+) rejected=(\d+)',msg)
print(m.group(0) if m else 'missing final stats')
assert p.returncode==0 and m and int(m[1])==602 and int(m[2])==0
assert 'Optics replay saved' in msg
assert ('Optics layered preview enabled' in msg)==args.layered
print(re.search('Optics QA n=.+',msg).group(0))
from audit_live import verify
verify()
from visibility import visibility
visibility()
if args.cube==args.edge==768:
    destination=root/'Results/Studies'
    destination.mkdir(parents=True,exist_ok=True)
    prefix='layered' if args.layered else 'full'
    for stage in ('Reference','Clean','Moved'):
        shutil.copyfile(root/f'Sim/Saved/Optics/{stage}.png',destination/f'{prefix}_{stage}.png')
