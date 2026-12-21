"""Acquire stepped frame sequences with bounded read-ahead during heavy sensor noise.

Only change the reader scheduling. The simulation, time stamps, calibration, noise
indices and causal tracker are identical to cache_trial.py. Never substitute a
frame on an overrun. Each discontinuous clip is rejected by profile_run.collect.
"""
from cache_trial import (design,inputs,out,read_json,save_json,shutil,ROOT,collect,
                         launch_capture,SimpleNamespace,hashlib,sys)
from threading import Event,Thread
from queue import Queue,Empty,Full
import time

class Reader:
    def __init__(self,stream):
        self.stream=stream
        self.q=Queue(18)
        self.stop=Event()
        self.max_pending=0
        self.thread=Thread(target=self.pump,daemon=True)
        self.stats_read={}
    def __enter__(self):
        self.stream.latest=False
        self.thread.start()
        return self
    def __exit__(self,*_):
        self.stop.set()
        self.thread.join(timeout=8)
        if self.thread.is_alive():raise RuntimeError('failed to stop local image reader')
    def put(self,item):
        while not self.stop.is_set():
            try:
                self.q.put(item,timeout=.1)
                self.max_pending=max(self.max_pending,self.q.qsize())
                return
            except Full:pass
    def pump(self):
        try:
            current=-1
            n=0
            while not self.stop.is_set():
                try:frame=self.stream.read(.35)
                except TimeoutError:continue
                self.stats_read=self.stream.stats()
                key=frame.meta.get('seek_stamp',-1)
                if current!=key:current=key;n=0
                # Each new seek defines a separate 30-sample replay. Ignore
                # extra frames after this interval, never a frame inside it.
                if key>0 and n>=30:continue
                self.put(frame)
                n+=1
        except Exception as err:self.put(err)
    def read(self,timeout):
        try:v=self.q.get(timeout=timeout)
        except Empty:raise TimeoutError('sensor reader did not receive a complete sequence')
        if isinstance(v,Exception):raise v
        return v
    def stats(self):return dict(self.stats_read,max_pending=self.max_pending,capacity=self.q.maxsize)

def driver(sub,model,folder,noise):
    with Reader(sub) as buffered:
        summary=collect(buffered,model,folder,noise)
        summary.update(reader='buffered',reader_sha256=hashlib.sha256((ROOT/'buffered_trial.py').read_bytes()).hexdigest())
        return summary

def run(name):
    folder=out/name
    config=design(name)
    if not config['electrons']:raise ValueError('choose a matched noise trial')
    if (folder/'run.json').exists():raise ValueError('capture already complete')
    if shutil.disk_usage(ROOT).free<9e9:raise OSError('low disk')
    sha=inputs()
    assert sha==read_json(out/'135/plan.json')['sha256']
    folder.mkdir(parents=True,exist_ok=True)
    old=folder/'run.log'
    if old.exists():
        diagnostic=folder/f'Interrupted_{time.time_ns()}.log'
        shutil.copyfile(old,diagnostic)
    save_json(folder/'plan.json',dict(**config,sha256=sha))
    args=SimpleNamespace(label='mount',edge=1024,step_hz=12,**config)
    launch_capture(folder,args,sha,driver,325)
if __name__=='__main__':run(sys.argv[1])
