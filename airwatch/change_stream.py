"""Stream level evidence, conditional jump measurements and fixed follow-ups at 5 Hz."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from .anchor_trial import Anchors
from .arrival import ArrivalQueue,lines
from .joint_change import KEEP,POLICIES,WINDOW
from .joint_observer import Observer
from .rapid_scale import project
from .step_stream import StepObserver,TargetFeed
from .track_stream import Associations,contributors

FOLLOW = 2.2


class Reporter:
    """One target in one camera epoch, with bounded fit and follow-up histories."""
    def __init__(self):
        self.monitor = Observer()
        self.anchors = Anchors()
        self.history = deque(maxlen=WINDOW+KEEP)
        self.fits = deque(maxlen=KEEP)
        self.last = set()
        self.pending = deque()

    def finish(self,reason):
        dropped = [dict(event,status=reason) for event in self.pending]
        self.pending.clear()
        return dropped

    def push(self,p,support):
        row,votes = self.monitor.push(p)
        q = self.monitor.rapid.geometry.q
        ages = self.anchors.push(p.stamp,p,len(q))
        peak = project(p,row,'peak')
        out = dict(t=p.stamp,link_epoch=p.epoch,support=support,peak=peak,
                   since_unique_s=None,since_continuous_s=None,followups=[])
        if ages:
            out['since_unique_s'],out['since_continuous_s'] = [
                None if t is None else p.stamp-t for t in ages]
        if len(q)<=1:
            self.history.clear()
            self.fits.clear()
            self.last.clear()
            out['followups'] = self.finish('lost_support')
        if q:
            self.history.append(support)
        if row is None:
            return out

        out['mean_links'] = contributors(self.history,peak['samples'])
        out['slow_radius_m'] = row['slow_radius']
        jump = row.get('change')
        if jump:
            v = jump['visual']
            self.fits.append(dict(onset_s=jump['onset_s'],fitted_s=p.stamp,
                report_jump_enu_m=jump['enu_m'],optical_jump_right_up_m=[v['right_m'],v['up_m']],
                jump_links=contributors(self.history,WINDOW)))
        out['active'] = [k for k in POLICIES if votes[k]]
        out['started'] = [k for k in out['active'] if k not in self.last]
        self.last = set(out['active'])
        if out['started']:
            if len(self.pending)>=64:
                raise ValueError('expected a 5 Hz stream')
            self.pending.append(dict(first_s=p.stamp,methods=out['started']))
        while self.pending and p.stamp>=self.pending[0]['first_s']+FOLLOW:
            event = self.pending.popleft()
            out['followups'].append(dict(event,status='measured',
                active_now=[k for k in event['methods'] if votes[k]],
                center_m=peak['center_m'],samples=peak['samples']))
        out['changes'] = []
        for fit in self.fits:
            methods = [k for k,t in row['onsets'].items() if t==fit['onset_s']]
            if methods:
                out['changes'].append(dict(fit,methods=methods))
        if sum(len(a['methods']) for a in out['changes'])!=len(row['onsets']):
            raise ValueError('expired jump still referenced')
        return out


class Adapter(StepObserver):
    def __init__(self,target):
        super().__init__(5,2.25)
        self.target = target
        self.links = Associations(5)
        self.reporter = Reporter()

    def advance(self,p):
        support = next((r['support'] for r in self.links.checks if r['report_id']==self.target
                        and r.get('packet_t')==p.stamp),'none')
        return self.reporter.push(p,support)


def stream(events,queue,target):
    if (not isinstance(target,str) or not 0<len(target)<=80 or queue.pending
            or queue.feed.stamps or queue.closed):
        raise ValueError('expected target ID and a fresh arrival queue')
    feed = queue.feed = TargetFeed(target)
    observer = epoch = None
    for i,frame in enumerate(queue.frames(events)):
        dropped = []
        if observer is None or epoch!=frame.get('epoch'):
            if observer:
                dropped = observer.reporter.finish('camera_change')
            epoch = frame.get('epoch')
            observer = Adapter(target)
        yield dict(observer.frame(frame,feed,i),camera_epoch=epoch,unfinished=dropped)
    dropped = observer.reporter.finish('end_of_input') if observer else []
    if feed.new or dropped:
        queue.counts['target_without_exposure'] += len(feed.new)
        yield dict(t=None,id=target,camera_epoch=epoch,decision_s=None,simulated_flush=False,
                   health='no_exposure',link='no_exposure',unfinished=dropped,
                   reports=[dict(t=t,peak=dict(status='no_exposure'),support='none',
                                 link_epoch=None,since_unique_s=None,since_continuous_s=None,
                                 followups=[]) for t,_ in feed.new])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=Path)
    parser.add_argument('--id',required=True)
    parser.add_argument('--hold-ms',type=int,default=250)
    args = parser.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),queue,args.id):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)
